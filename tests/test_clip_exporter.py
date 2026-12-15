"""Behavioral coverage for clips/clip_exporter.py.

Nothing previously exercised export_clips' ffmpeg argv construction, the
pre_roll clamping at the start of a video, or the partial-file cleanup on a
timed-out or failed ffmpeg call. subprocess.run and shutil.which are mocked
throughout — no real ffmpeg binary or video file is touched.
"""

from __future__ import annotations

import subprocess

import pytest

from clips import clip_exporter
from events.scoring_event import ScoringEvent
from tests.conftest import fake_completed_process as _completed


def _make_event(timestamp_seconds: float, frame_index: int = 0) -> ScoringEvent:
    """A real ScoringEvent, not a duck-typed stand-in: a field rename on the
    real dataclass breaks this suite the same way it breaks
    test_scoring_event.py, instead of a `_FakeEvent` that quietly keeps the
    old shape working here while the real integration is broken.
    """
    return ScoringEvent(
        frame_index=frame_index,
        timestamp_seconds=timestamp_seconds,
        confidence=1.0,
        ball_center=(0, 0),
    )


@pytest.fixture(autouse=True)
def ffmpeg_present(monkeypatch):
    monkeypatch.setattr(clip_exporter.shutil, "which", lambda name: "/usr/bin/ffmpeg")


def _succeeding_run(captured: dict):
    """A subprocess.run stand-in for a successful ffmpeg call: records the
    argv and kwargs it was invoked with, and writes the output file so
    existence checks and partial-cleanup logic see a real write."""

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        clip_exporter.Path(cmd[-1]).write_bytes(b"fake-mp4")
        return _completed(0)

    return fake_run


class TestCheckFfmpeg:
    def test_missing_ffmpeg_raises_oserror(self, monkeypatch, tmp_path):
        monkeypatch.setattr(clip_exporter.shutil, "which", lambda name: None)

        with pytest.raises(OSError, match="ffmpeg not found"):
            clip_exporter.export_clips(
                "video.mp4", [_make_event(10.0)], str(tmp_path / "out")
            )


class TestExportClips:
    def test_builds_expected_ffmpeg_argv_and_returns_path(self, monkeypatch, tmp_path):
        captured = {}
        monkeypatch.setattr(clip_exporter.subprocess, "run", _succeeding_run(captured))

        event = _make_event(timestamp_seconds=20.0, frame_index=42)
        result = clip_exporter.export_clips(
            "input.mp4", [event], str(tmp_path / "out"), pre_roll=4.0, post_roll=2.0
        )

        assert len(result) == 1
        cmd = captured["cmd"]
        assert cmd[0] == "ffmpeg"
        assert cmd[cmd.index("-ss") + 1] == "16.0"  # 20 - 4
        assert cmd[cmd.index("-t") + 1] == "6.0"    # (20 + 2) - 16
        assert cmd[cmd.index("-i") + 1] == "input.mp4"
        assert cmd[cmd.index("-c:v") + 1] == "libx264"
        assert cmd[cmd.index("-crf") + 1] == "23"
        assert cmd[cmd.index("-preset") + 1] == "fast"
        assert cmd[cmd.index("-c:a") + 1] == "aac"

    def test_default_pre_and_post_roll_are_4_and_2_seconds(self, monkeypatch, tmp_path):
        """Pins export_clips' own pre_roll/post_roll defaults on their own:
        every other argv-asserting test above passes them explicitly, so none
        of those would catch a changed default."""
        captured = {}
        monkeypatch.setattr(clip_exporter.subprocess, "run", _succeeding_run(captured))

        clip_exporter.export_clips("input.mp4", [_make_event(20.0)], str(tmp_path / "out"))

        cmd = captured["cmd"]
        assert cmd[cmd.index("-ss") + 1] == "16.0"  # 20 - default pre_roll (4.0)
        assert cmd[cmd.index("-t") + 1] == "6.0"    # (20 + default post_roll (2.0)) - 16

    def test_pre_roll_clamps_start_to_zero_near_video_start(self, monkeypatch, tmp_path):
        captured = {}
        monkeypatch.setattr(clip_exporter.subprocess, "run", _succeeding_run(captured))

        # 1s into the video with a 4s pre_roll: start must clamp to 0, and the
        # duration must stretch to cover the gap rather than staying pre+post.
        event = _make_event(timestamp_seconds=1.0)
        clip_exporter.export_clips(
            "input.mp4", [event], str(tmp_path / "out"), pre_roll=4.0, post_roll=2.0
        )

        cmd = captured["cmd"]
        assert cmd[cmd.index("-ss") + 1] == "0.0"
        assert cmd[cmd.index("-t") + 1] == "3.0"  # (1 + 2) - 0

    def test_output_filename_zero_pads_index_past_two_digits(self, monkeypatch, tmp_path):
        """`{i:03d}` zero-pads to 3 digits; the cleanup tests below only ever
        check a hardcoded '_001_' string, which would stay green even if this
        padding broke for i >= 100."""
        captured = {}
        monkeypatch.setattr(clip_exporter.subprocess, "run", _succeeding_run(captured))

        events = [_make_event(float(n)) for n in range(1, 101)]
        result = clip_exporter.export_clips("input.mp4", events, str(tmp_path / "out"))

        assert len(result) == 100
        assert (tmp_path / "out" / "input_basket_100_t100.0s.mp4").exists()

    def test_output_filename_uses_video_stem_not_full_path(self, monkeypatch, tmp_path):
        """video_name is derived from Path(video_path).stem — this must strip
        both the directory and the extension, including a filename with a
        space (CLAUDE.md pitfall #7: real sample filenames contain spaces)."""
        captured = {}
        monkeypatch.setattr(clip_exporter.subprocess, "run", _succeeding_run(captured))

        nested_video = tmp_path / "videos" / "game one.mp4"
        clip_exporter.export_clips(
            str(nested_video), [_make_event(5.0)], str(tmp_path / "out")
        )

        assert (tmp_path / "out" / "game one_basket_001_t5.0s.mp4").exists()

    def test_forwards_timeout_to_subprocess_run(self, monkeypatch, tmp_path):
        """A regression guard for the per-call timeout wiring: a wedged ffmpeg
        with no timeout forwarded would hang the whole batch forever (see
        export_clips' docstring)."""
        captured = {}
        monkeypatch.setattr(clip_exporter.subprocess, "run", _succeeding_run(captured))

        clip_exporter.export_clips(
            "input.mp4", [_make_event(5.0)], str(tmp_path / "out"), timeout=37.0
        )

        assert captured["kwargs"]["timeout"] == 37.0

    def test_timeout_marks_event_failed_removes_partial_and_continues(self, monkeypatch, tmp_path):
        out_dir = tmp_path / "out"
        calls = {"n": 0}

        def fake_run(cmd, **kwargs):
            calls["n"] += 1
            out_file = clip_exporter.Path(cmd[-1])
            if calls["n"] == 1:
                out_file.write_bytes(b"partial-garbage")
                raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs.get("timeout", 1))
            out_file.write_bytes(b"fake-mp4")
            return _completed(0)

        monkeypatch.setattr(clip_exporter.subprocess, "run", fake_run)

        events = [_make_event(5.0), _make_event(50.0)]
        result = clip_exporter.export_clips("input.mp4", events, str(out_dir))

        assert len(result) == 1  # only the second clip succeeded
        first_clip = out_dir / "input_basket_001_t5.0s.mp4"
        assert not first_clip.exists()  # partial output from the timed-out call was removed

    def test_nonzero_returncode_marks_event_failed_removes_partial_and_continues(
        self, monkeypatch, tmp_path
    ):
        out_dir = tmp_path / "out"
        calls = {"n": 0}

        def fake_run(cmd, **kwargs):
            calls["n"] += 1
            out_file = clip_exporter.Path(cmd[-1])
            if calls["n"] == 1:
                out_file.write_bytes(b"partial-garbage")
                return _completed(returncode=1)
            out_file.write_bytes(b"fake-mp4")
            return _completed(0)

        monkeypatch.setattr(clip_exporter.subprocess, "run", fake_run)

        events = [_make_event(5.0), _make_event(50.0)]
        result = clip_exporter.export_clips("input.mp4", events, str(out_dir))

        assert len(result) == 1
        first_clip = out_dir / "input_basket_001_t5.0s.mp4"
        assert not first_clip.exists()

    def test_cleanup_does_not_remove_a_file_untouched_by_this_call(self, monkeypatch, tmp_path):
        """A failure before ffmpeg ever opens the output must not delete a
        pre-existing clip from an earlier successful run at the same path."""
        out_dir = tmp_path / "out"
        out_dir.mkdir()
        existing = out_dir / "input_basket_001_t5.0s.mp4"
        existing.write_bytes(b"already-there-from-a-prior-run")

        def fake_run(cmd, **kwargs):
            # ffmpeg fails without ever touching the output file.
            return _completed(returncode=1)

        monkeypatch.setattr(clip_exporter.subprocess, "run", fake_run)

        result = clip_exporter.export_clips("input.mp4", [_make_event(5.0)], str(out_dir))

        assert result == []
        assert existing.read_bytes() == b"already-there-from-a-prior-run"

    def test_remove_partial_unlink_failure_is_reported_not_swallowed(
        self, monkeypatch, tmp_path, capsys
    ):
        """Regression guard for commit b01ea65: _remove_partial's except block
        must print the failure instead of swallowing it silently."""

        def fake_run(cmd, **kwargs):
            clip_exporter.Path(cmd[-1]).write_bytes(b"partial-garbage")
            return _completed(returncode=1)

        def failing_unlink(self, missing_ok=False):
            raise OSError("disk full")

        monkeypatch.setattr(clip_exporter.subprocess, "run", fake_run)
        monkeypatch.setattr(clip_exporter.Path, "unlink", failing_unlink)

        clip_exporter.export_clips("input.mp4", [_make_event(5.0)], str(tmp_path / "out"))

        printed = capsys.readouterr().out
        assert "Could not remove partial clip" in printed
        assert "disk full" in printed
