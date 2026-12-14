"""
detect/basket_detector.py
Uses the custom-trained YOLOv8 model to detect both the basketball and hoop.
"""

import hashlib
from enum import IntEnum
from pathlib import Path
from typing import Optional

from ultralytics import YOLO
import numpy as np


class ModelClass(IntEnum):
    """Class indices of the custom-trained model, in `names` order from data.yaml.

    Mirrors an external artifact: if a replacement model orders or numbers its
    classes differently these values must change with it, or ball and hoop are
    silently swapped and the pipeline emits zero events without erroring.
    """

    BALL = 0   # 'basketball'
    HOOP = 1   # 'hoop'


# Part of the documented module surface — kept as plain names so existing
# callers and the README module reference stay valid.
BALL_CLASS = ModelClass.BALL
HOOP_CLASS = ModelClass.HOOP


def _verify_sha256(model_path: str, expected: str) -> None:
    """Abort before the checkpoint is unpickled if it is not the expected file.

    Read in chunks rather than all at once: checkpoints can be arbitrarily large
    and this runs before anything else in __init__.

    Residual limitation: this hashes the file by name and YOLO() then reopens it
    by name, so a writer that swaps the file in between is not caught. Closing
    that window would need the loader to accept an open descriptor, which
    ultralytics does not. It raises the bar from "any file at this path" to
    "the file at this path at check time"; it is not a substitute for only
    putting trusted weights in data/models/.
    """
    expected = expected.strip().lower()
    if not expected:
        # Supplying "" almost always means a config or env lookup came back
        # empty, i.e. the caller believes verification is on. Failing loudly
        # beats silently loading an unverified pickle.
        raise ValueError(
            "expected_sha256 was supplied but blank — refusing to load unverified. "
            "Pass None to skip verification deliberately."
        )

    digest = hashlib.sha256()
    with Path(model_path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)

    actual = digest.hexdigest()
    if actual != expected:
        raise ValueError(
            f"Model checksum mismatch for {model_path}: "
            f"expected {expected}, got {actual}"
        )


class BasketDetector:
    def __init__(
        self,
        model_path: str = "data/models/basketball.pt",
        confidence: float = 0.35,
        expected_sha256: Optional[str] = None,
    ):
        # YOLO() loads .pt checkpoints via pickle-based torch.load, which executes
        # code embedded in the file. The weights are not in the repo (see RUNBOOK)
        # and carry no signature, so pass expected_sha256 whenever they came from
        # anywhere you would not run an arbitrary script from.
        #
        # `is not None`, not truthiness: a caller wiring this from an env var or
        # config value that resolves to "" means "verify", and a truthiness test
        # would hand them the no-verification path without a word.
        if expected_sha256 is not None:
            _verify_sha256(model_path, expected_sha256)

        print(f"  Loading custom basketball model ({model_path}) ...")
        self.model = YOLO(model_path)
        self.confidence = confidence

    def detect(self, frame: np.ndarray) -> dict:
        results = self.model(frame, verbose=False)[0]

        balls = []
        hoops = []

        for box in results.boxes:
            cls = int(box.cls[0])
            conf = float(box.conf[0])
            if conf < self.confidence:
                continue

            x1, y1, x2, y2 = box.xyxy[0].tolist()
            det = {
                "box": [int(x1), int(y1), int(x2), int(y2)],
                "confidence": conf,
                "center": (int((x1 + x2) / 2), int((y1 + y2) / 2)),
            }

            if cls == ModelClass.BALL:
                balls.append(det)
            elif cls == ModelClass.HOOP:
                hoops.append(det)

        # Every hoop, most confident first. A gym often has side hoops in view,
        # and the most confident one is frequently not the one being played on,
        # so scoring checks them all (issue 15). "hoop" stays as the single
        # most confident one for callers that only want one.
        hoops.sort(key=lambda d: d["confidence"], reverse=True)
        # Same for balls: a second ball (on the floor, on the sideline) can be
        # more confident than the shot. Scoring follows each one separately.
        balls.sort(key=lambda d: d["confidence"], reverse=True)
        height, width = frame.shape[:2]

        return {
            "ball": balls[0] if balls else None,
            "balls": balls,
            "hoop": hoops[0] if hoops else None,
            "hoops": hoops,
            # Native ints, not numpy integers: matches the explicit int() casts
            # in `det` above so the whole contract is plain Python.
            "frame_shape": (int(height), int(width)),
        }
