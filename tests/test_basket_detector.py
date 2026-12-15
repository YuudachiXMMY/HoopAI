"""Behavioral coverage for detect/basket_detector.py.

Nothing previously exercised BasketDetector.detect()'s box-selection logic or
_verify_sha256's checksum gate with real inputs — tests/test_pipeline_cli.py
only checks hoopal.py's static contract with this module via AST, never
instantiating BasketDetector or calling YOLO.

`ultralytics.YOLO` is mocked throughout: no real model weights are loaded.
"""

from __future__ import annotations

import hashlib
from unittest.mock import MagicMock

import numpy as np
import pytest

from detect import basket_detector
from detect.basket_detector import BasketDetector, ModelClass, _verify_sha256


def _fake_box(cls: int, conf: float, xyxy=(0.0, 0.0, 10.0, 10.0)):
    box = MagicMock()
    box.cls = [cls]
    box.conf = [conf]
    xyxy_tensor = MagicMock()
    xyxy_tensor.tolist.return_value = list(xyxy)
    box.xyxy = [xyxy_tensor]
    return box


def _fake_yolo(boxes):
    """A YOLO-model stand-in: calling it returns [results], results.boxes = boxes."""
    results = MagicMock()
    results.boxes = boxes
    model = MagicMock()
    model.return_value = [results]
    return model


# Shared by every TestDetect case except test_no_detections_returns_none_for_both,
# which needs its own (50, 50, 3) shape to make its frame_shape assertion meaningful.
_FRAME = np.zeros((100, 200, 3), dtype=np.uint8)


class TestModelClass:
    def test_values_match_documented_data_yaml_order(self):
        """Pins the literal values, not just the routing that uses them.

        ModelClass mirrors an external artifact (names order in data.yaml:
        ['basketball', 'hoop'], see the class docstring). TestDetect below
        builds its fixtures from the enum members themselves, so it would
        stay green even if BALL and HOOP were silently swapped — only a
        literal-value assertion like this one catches that regression
        (CLAUDE.md pitfall #1: a swap makes the pipeline emit zero events
        without erroring).
        """
        assert ModelClass.BALL == 0
        assert ModelClass.HOOP == 1


class TestVerifySha256:
    def test_matching_checksum_passes(self, tmp_path):
        weights = tmp_path / "model.pt"
        weights.write_bytes(b"fake-weights")
        expected = hashlib.sha256(b"fake-weights").hexdigest()

        _verify_sha256(str(weights), expected)  # does not raise

    def test_mismatched_checksum_raises(self, tmp_path):
        weights = tmp_path / "model.pt"
        weights.write_bytes(b"fake-weights")

        with pytest.raises(ValueError, match="checksum mismatch"):
            _verify_sha256(str(weights), "0" * 64)

    def test_blank_expected_raises_rather_than_skip(self, tmp_path):
        weights = tmp_path / "model.pt"
        weights.write_bytes(b"fake-weights")

        with pytest.raises(ValueError, match="refusing to load unverified"):
            _verify_sha256(str(weights), "")

    def test_is_case_insensitive(self, tmp_path):
        weights = tmp_path / "model.pt"
        weights.write_bytes(b"fake-weights")
        expected = hashlib.sha256(b"fake-weights").hexdigest().upper()

        _verify_sha256(str(weights), expected)  # does not raise


class TestBasketDetectorInit:
    def test_no_expected_sha256_skips_verification(self, tmp_path, monkeypatch):
        weights = tmp_path / "model.pt"
        weights.write_bytes(b"anything")

        called = {"verified": False}

        def fake_verify(*a, **k):
            called["verified"] = True

        monkeypatch.setattr(basket_detector, "_verify_sha256", fake_verify)
        monkeypatch.setattr(basket_detector, "YOLO", lambda path: MagicMock())

        BasketDetector(model_path=str(weights), expected_sha256=None)

        assert called["verified"] is False

    def test_expected_sha256_triggers_verification_before_load(self, tmp_path, monkeypatch):
        weights = tmp_path / "model.pt"
        weights.write_bytes(b"anything")

        order = []
        monkeypatch.setattr(
            basket_detector, "_verify_sha256", lambda *a, **k: order.append("verify")
        )
        monkeypatch.setattr(
            basket_detector, "YOLO", lambda path: order.append("load") or MagicMock()
        )

        BasketDetector(model_path=str(weights), expected_sha256="deadbeef")

        assert order == ["verify", "load"]


class TestDetect:
    def test_picks_highest_confidence_box_per_class(self, monkeypatch):
        boxes = [
            _fake_box(ModelClass.BALL, 0.5),
            _fake_box(ModelClass.BALL, 0.9),  # should win
            _fake_box(ModelClass.HOOP, 0.6),
        ]
        monkeypatch.setattr(basket_detector, "YOLO", lambda path: _fake_yolo(boxes))

        detector = BasketDetector(model_path="ignored.pt")
        result = detector.detect(_FRAME)

        assert result["ball"]["confidence"] == pytest.approx(0.9)
        assert result["hoop"]["confidence"] == pytest.approx(0.6)

    def test_boxes_below_confidence_threshold_are_dropped(self, monkeypatch):
        boxes = [_fake_box(ModelClass.BALL, 0.1)]
        monkeypatch.setattr(basket_detector, "YOLO", lambda path: _fake_yolo(boxes))

        detector = BasketDetector(model_path="ignored.pt", confidence=0.35)
        result = detector.detect(_FRAME)

        assert result["ball"] is None

    def test_default_confidence_threshold_is_0_35(self, monkeypatch):
        """Pins the default on its own: test_boxes_below_confidence_threshold_are_dropped
        above always passes confidence=0.35 explicitly, so it would stay green
        even if the __init__ default itself changed.
        """
        boxes = [_fake_box(ModelClass.BALL, 0.3)]  # below 0.35, above 0.1
        monkeypatch.setattr(basket_detector, "YOLO", lambda path: _fake_yolo(boxes))

        detector = BasketDetector(model_path="ignored.pt")  # confidence not passed
        result = detector.detect(_FRAME)

        assert result["ball"] is None

    def test_no_detections_returns_none_for_both(self, monkeypatch):
        monkeypatch.setattr(basket_detector, "YOLO", lambda path: _fake_yolo([]))

        detector = BasketDetector(model_path="ignored.pt")
        result = detector.detect(np.zeros((50, 50, 3), dtype=np.uint8))

        assert result == {
            "ball": None,
            "hoop": None,
            "hoops": [],
            "frame_shape": (50, 50),
        }

    def test_detection_fields_are_plain_python_ints_not_numpy(self, monkeypatch):
        boxes = [_fake_box(ModelClass.BALL, 0.8, xyxy=(1.4, 2.6, 11.4, 12.6))]
        monkeypatch.setattr(basket_detector, "YOLO", lambda path: _fake_yolo(boxes))

        detector = BasketDetector(model_path="ignored.pt")
        result = detector.detect(_FRAME)

        ball = result["ball"]
        assert all(isinstance(v, int) for v in ball["box"])
        assert all(isinstance(v, int) for v in ball["center"])
        assert all(isinstance(v, int) for v in result["frame_shape"])
