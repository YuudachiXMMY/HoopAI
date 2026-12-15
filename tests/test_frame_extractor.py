"""Behavioral coverage for ingest/frame_extractor.py.

Nothing previously exercised this module's actual frame/timestamp math or its
error paths with a real OpenCV call — tests/test_extract_frames.py covers the
unrelated scripts/extract_frames.py labeling utility, and
tests/test_pipeline_cli.py only checks the CLI's static contract with
get_video_info via AST, never calling into cv2 at all.

cv2.VideoCapture is mocked throughout: these are unit tests for the sampling,
validation, and resource-cleanup logic in this file, not an integration test
of OpenCV itself.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np
import pytest

from ingest import frame_extractor


def _fake_capture(
    *,
    opened: bool,
    fps: float,
    frame_count: int,
    frames: list[np.ndarray],
    width: int | None = None,
    height: int | None = None,
):
    """A cv2.VideoCapture stand-in good enough for extract_frames' and
    get_video_info's needs. width/height default to unset: extract_frames
    never reads them, so leaving them None there still trips the
    "unexpected prop" guard if that ever changes.
    """
    cap = MagicMock()
    cap.isOpened.return_value = opened

    def get(prop):
        if prop == frame_extractor.cv2.CAP_PROP_FPS:
            return fps
        if prop == frame_extractor.cv2.CAP_PROP_FRAME_COUNT:
            return frame_count
        if width is not None and prop == frame_extractor.cv2.CAP_PROP_FRAME_WIDTH:
            return width
        if height is not None and prop == frame_extractor.cv2.CAP_PROP_FRAME_HEIGHT:
            return height
        raise AssertionError(f"unexpected cap.get() prop: {prop}")

    cap.get.side_effect = get

    remaining = list(frames)

    def read():
        if remaining:
            return True, remaining.pop(0)
        return False, None

    cap.read.side_effect = read
    return cap


@pytest.fixture
def video_path(tmp_path):
    """A touched-but-empty video file: every test here mocks cv2.VideoCapture,
    so only the path needs to exist, not real video content."""
    video = tmp_path / "clip.mp4"
    video.touch()
    return video


def test_sample_every_n_below_one_raises_before_any_iteration(video_path):
    # No cv2.VideoCapture patch at all: if this raised lazily inside the
    # generator body instead of eagerly, the call below would return a
    # generator object rather than raising, and this assertion would never
    # see the real failure mode (ZeroDivisionError / silent negative step).
    with pytest.raises(ValueError, match="sample_every_n must be >= 1"):
        frame_extractor.extract_frames(str(video_path), sample_every_n=0)


def test_missing_video_raises_file_not_found(tmp_path):
    missing = tmp_path / "does_not_exist.mp4"

    with pytest.raises(FileNotFoundError, match="Video not found"):
        frame_extractor.extract_frames(str(missing))


def test_unopenable_video_raises_runtime_error_and_releases(video_path, monkeypatch):
    cap = _fake_capture(opened=False, fps=30.0, frame_count=0, frames=[])
    monkeypatch.setattr(frame_extractor.cv2, "VideoCapture", lambda path: cap)

    with pytest.raises(RuntimeError, match="Could not open video"):
        frame_extractor.extract_frames(str(video_path))

    cap.release.assert_called_once()


def test_zero_fps_raises_runtime_error_and_releases(video_path, monkeypatch):
    cap = _fake_capture(opened=True, fps=0.0, frame_count=10, frames=[])
    monkeypatch.setattr(frame_extractor.cv2, "VideoCapture", lambda path: cap)

    with pytest.raises(RuntimeError, match="unusable fps"):
        frame_extractor.extract_frames(str(video_path))

    cap.release.assert_called_once()


def test_samples_every_nth_frame_with_correct_timestamps(video_path, monkeypatch):
    frames = [np.zeros((2, 2, 3), dtype=np.uint8) for _ in range(6)]
    cap = _fake_capture(opened=True, fps=10.0, frame_count=len(frames), frames=frames)
    monkeypatch.setattr(frame_extractor.cv2, "VideoCapture", lambda path: cap)

    results = list(frame_extractor.extract_frames(str(video_path), sample_every_n=2))

    assert [r[0] for r in results] == [0, 2, 4]
    assert [r[1] for r in results] == pytest.approx([0.0, 0.2, 0.4])
    cap.release.assert_called_once()


def test_breaking_out_of_iteration_still_releases_capture(video_path, monkeypatch):
    frames = [np.zeros((2, 2, 3), dtype=np.uint8) for _ in range(5)]
    cap = _fake_capture(opened=True, fps=5.0, frame_count=len(frames), frames=frames)
    monkeypatch.setattr(frame_extractor.cv2, "VideoCapture", lambda path: cap)

    gen = frame_extractor.extract_frames(str(video_path), sample_every_n=1)
    next(gen)
    gen.close()

    cap.release.assert_called_once()


def test_get_video_info_returns_expected_fields(monkeypatch):
    cap = _fake_capture(
        opened=True, fps=24.0, frame_count=240, frames=[], width=1920, height=1080
    )
    monkeypatch.setattr(frame_extractor.cv2, "VideoCapture", lambda path: cap)

    info = frame_extractor.get_video_info("ignored.mp4")

    assert info == {
        "fps": 24.0,
        "frame_count": 240,
        "width": 1920,
        "height": 1080,
        "duration_seconds": 10.0,
    }
    cap.release.assert_called_once()


def test_get_video_info_tolerates_zero_fps(monkeypatch):
    cap = _fake_capture(
        opened=True, fps=0.0, frame_count=100, frames=[], width=640, height=480
    )
    monkeypatch.setattr(frame_extractor.cv2, "VideoCapture", lambda path: cap)

    info = frame_extractor.get_video_info("ignored.mp4")

    assert info["duration_seconds"] == 0
    cap.release.assert_called_once()


def test_get_video_info_unopenable_raises_runtime_error_and_releases(monkeypatch):
    cap = MagicMock()
    cap.isOpened.return_value = False
    monkeypatch.setattr(frame_extractor.cv2, "VideoCapture", lambda path: cap)

    with pytest.raises(RuntimeError, match="Could not open video"):
        frame_extractor.get_video_info("ignored.mp4")

    cap.release.assert_called_once()
