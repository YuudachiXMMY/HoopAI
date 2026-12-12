"""One bad video in a batch must not abort the rest, and must say why it failed.

scripts/extract_frames.py is a manual labeling utility invoked as
`extract_frames.py ~/Videos/*.MOV`. A `subprocess.CalledProcessError` from any
single video's ffprobe/avconvert/ffmpeg call used to propagate out of main()'s
loop uncaught, killing the whole batch over one corrupt clip. These tests
mock `extract()` itself rather than the subprocess calls inside it, since the
behavior under test is main()'s loop control flow, not ffmpeg/ffprobe/avconvert
invocation (those have no model weights or binaries available in CI either).

`_error_detail()` is covered separately: `str(subprocess.CalledProcessError)`
never includes the captured stderr, so main()'s failure message would silently
drop the actual reason without it.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from scripts import extract_frames


def test_one_failing_video_does_not_abort_the_batch(tmp_path, monkeypatch, capsys):
    videos = [tmp_path / name for name in ("clip0.mov", "clip1.mov", "clip2.mov")]
    for video in videos:
        video.touch()

    def fake_extract(video, out_root, fps):
        if video.name == "clip1.mov":
            raise subprocess.CalledProcessError(1, ["ffmpeg"], stderr="moov atom not found")
        return 5

    monkeypatch.setattr(extract_frames, "_require", lambda tool: None)
    monkeypatch.setattr(extract_frames, "extract", fake_extract)
    monkeypatch.setattr(
        sys, "argv",
        ["extract_frames.py", *(str(v) for v in videos), "--out", str(tmp_path / "out")],
    )

    extract_frames.main()

    out = capsys.readouterr().out
    assert "Total: 10 frames" in out
    assert "clip1.mov: failed (moov atom not found), skipping" in out
    assert "Failed: clip1.mov" in out


def test_a_clean_batch_prints_no_failed_line(tmp_path, monkeypatch, capsys):
    video = tmp_path / "clip.mov"
    video.touch()

    monkeypatch.setattr(extract_frames, "_require", lambda tool: None)
    monkeypatch.setattr(extract_frames, "extract", lambda video, out_root, fps: 3)
    monkeypatch.setattr(
        sys, "argv",
        ["extract_frames.py", str(video), "--out", str(tmp_path / "out")],
    )

    extract_frames.main()

    out = capsys.readouterr().out
    assert "Total: 3 frames" in out
    assert "Failed" not in out


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (subprocess.CalledProcessError(1, ["ffprobe"], stderr="  invalid data  \n"), "invalid data"),
        (subprocess.CalledProcessError(1, ["ffmpeg"], stderr=""), "returned non-zero exit status"),
        (subprocess.CalledProcessError(1, ["ffmpeg"]), "returned non-zero exit status"),
    ],
)
def test_error_detail_prefers_captured_stderr_over_the_bare_exception(exc, expected):
    assert expected in extract_frames._error_detail(exc)
