"""The CLI's contract with the modules it wires together.

WHY THIS FILE EXISTS

`hoopal.py` read `info['duration']` from a `get_video_info()` that returns
`duration_seconds`. A one-word mismatch, and it meant the entry point raised
KeyError on every invocation it ever had — including every job the API queued,
since the worker shells out to this exact script.

It stayed invisible for two reasons worth remembering. The crash is in the
banner, three lines in, so there is no partial progress output to suggest the
pipeline ever started. And the original API inferred success from the number of
clips on disk rather than from the exit status, so a student saw "done, 0
baskets" — indistinguishable from a video with no baskets in it.

So these tests check the seam, not the computer vision: that the CLI asks each
module for things that module actually provides. They need no model weights, no
video, and no GPU — a mismatch of this kind is a static property of the code,
and a test that required a 23 MB checkpoint to catch a typo would not be run.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent
HOOPAL = REPO_ROOT / "hoopal.py"


def _subscript_keys(source: str, variable: str) -> set[str]:
    """Every literal string key read from `variable[...]` in the source."""
    keys: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id == variable
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
        ):
            keys.add(node.slice.value)
    return keys


def test_every_key_the_cli_reads_from_get_video_info_exists():
    """The regression test for the KeyError.

    Reads the CLI's source for `info[...]` accesses and compares them against
    the keys get_video_info actually builds. Fails against the previous code
    with `duration` named explicitly.
    """
    from ingest import frame_extractor

    wanted = _subscript_keys(HOOPAL.read_text(encoding="utf-8"), "info")
    assert wanted, "no info[...] accesses found — did hoopal.py stop using get_video_info?"

    provided = _subscript_keys(inspect.getsource(frame_extractor.get_video_info), "info")
    # The dict literal's own keys, plus anything assigned afterwards.
    tree = ast.parse(inspect.getsource(frame_extractor.get_video_info).lstrip())
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            provided |= {k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}

    missing = wanted - provided
    assert not missing, (
        f"hoopal.py reads {sorted(missing)} from get_video_info(), which never returns "
        f"{'it' if len(missing) == 1 else 'them'}. Provided keys: {sorted(provided)}"
    )


def test_get_video_info_reports_duration_under_the_name_the_cli_uses():
    """Pin the name from the other side, so renaming the key breaks here too."""
    from ingest.frame_extractor import get_video_info

    source = inspect.getsource(get_video_info)
    assert "duration_seconds" in source


@pytest.mark.parametrize(
    ("module_path", "symbol", "required_params"),
    [
        ("ingest.frame_extractor", "extract_frames", {"video_path", "sample_every_n"}),
        ("detect.basket_detector", "BasketDetector", {"model_path", "confidence"}),
        ("clips.clip_exporter", "export_clips", {"video_path", "events", "output_dir", "pre_roll", "post_roll"}),
    ],
)
def test_the_cli_calls_each_module_with_parameters_it_accepts(module_path, symbol, required_params):
    """The same class of bug, one layer out.

    hoopal.py passes all of these by keyword. A rename on either side is a
    TypeError at runtime — and, as above, one nothing would notice until a
    student uploaded a video.
    """
    import importlib

    target = getattr(importlib.import_module(module_path), symbol)
    accepted = set(inspect.signature(target).parameters)
    missing = required_params - accepted
    assert not missing, f"{symbol} does not accept {sorted(missing)}; hoopal.py passes them by keyword"


def test_the_cli_parses_and_defines_main():
    """Cheapest possible guard against a syntax error reaching the server.

    The worker runs this file with `sys.executable hoopal.py`, so a parse error
    surfaces only as a non-zero exit inside a container.
    """
    tree = ast.parse(HOOPAL.read_text(encoding="utf-8"))
    assert any(
        isinstance(node, ast.FunctionDef) and node.name == "main" for node in ast.walk(tree)
    ), "hoopal.py no longer defines main()"


def test_main_scans_events_and_exports_clip_without_video_or_weights(tmp_path, monkeypatch):
    """Exercise the orchestration seam with a fake input and all costly I/O mocked."""
    import sys

    import hoopal

    input_video = tmp_path / "input.mp4"
    input_video.touch()
    output_dir = tmp_path / "requested-output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "hoopal.py", "--input", str(input_video), "--output", str(output_dir),
            "--pre", "1.5", "--post", "2.5", "--sample", "1",
            "--confidence", "0.6", "--model", "unused.pt",
        ],
    )
    monkeypatch.setattr(
        hoopal,
        "get_video_info",
        lambda path: {"frame_count": 4, "fps": 10.0, "duration_seconds": 0.4},
    )
    frames = [
        (index, index / 10, object())
        for index in range(4)
    ]
    monkeypatch.setattr(hoopal, "extract_frames", lambda path, sample_every_n: iter(frames))

    detections = iter(
        {"ball": {"center": (50, y), "confidence": 0.9}, "hoop": {"box": [40, 40, 60, 60]}}
        for y in (30, 35, 40, 50)  # above the rim (y < 40-43), then through it
    )

    detector_instances = []

    class FakeDetector:
        def __init__(self, *, model_path, confidence):
            self.config = (model_path, confidence)
            detector_instances.append(self)

        def detect(self, frame):
            return next(detections)

    monkeypatch.setattr(hoopal, "BasketDetector", FakeDetector)
    exported = {}

    def fake_export(*, video_path, events, output_dir, pre_roll, post_roll):
        exported.update(
            video_path=video_path,
            events=list(events),
            output_dir=output_dir,
            pre_roll=pre_roll,
            post_roll=post_roll,
        )
        Path(output_dir, "highlight_001.mp4").write_bytes(b"test clip")

    monkeypatch.setattr(hoopal, "export_clips", fake_export)

    hoopal.main()

    assert detector_instances[0].config == ("unused.pt", 0.6)
    assert len(exported["events"]) == 1
    event = exported["events"][0]
    assert (event.frame_index, event.timestamp_seconds, event.ball_center) == (3, 0.3, (50, 50))
    assert exported == {
        "video_path": str(input_video), "events": [event], "output_dir": str(output_dir),
        "pre_roll": 1.5, "post_roll": 2.5,
    }
    assert (output_dir / "highlight_001.mp4").read_bytes() == b"test clip"


def test_main_threads_a_non_default_min_downward_frames_to_the_detector(tmp_path, monkeypatch):
    """`--min-downward-frames` must reach `ScoringEventDetector` as the value
    actually passed, not merely coincide with its own default (2).

    Two descending ball frames that pass through the hoop are only enough to satisfy
    `_is_moving_down()` when `min_downward_frames=1` — the default of 2 would
    need a third frame this test never provides. A pass here is possible only
    if `--min-downward-frames 1` was genuinely threaded through, not dropped
    in favor of the constructor's own default.
    """
    import sys

    import hoopal

    input_video = tmp_path / "input.mp4"
    input_video.touch()
    output_dir = tmp_path / "requested-output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "hoopal.py", "--input", str(input_video), "--output", str(output_dir),
            "--sample", "1", "--min-downward-frames", "1",
        ],
    )
    monkeypatch.setattr(
        hoopal,
        "get_video_info",
        lambda path: {"frame_count": 2, "fps": 10.0, "duration_seconds": 0.2},
    )
    frames = [(index, index / 10, object()) for index in range(2)]
    monkeypatch.setattr(hoopal, "extract_frames", lambda path, sample_every_n: iter(frames))

    detections = iter(
        {"ball": {"center": (50, y), "confidence": 0.9}, "hoop": {"box": [40, 40, 60, 60]}}
        for y in (40, 49)  # at the rim (counts as above), then through it
    )
    monkeypatch.setattr(
        hoopal,
        "BasketDetector",
        lambda *, model_path, confidence: type("_", (), {"detect": staticmethod(lambda frame: next(detections))})(),
    )
    exported = {}

    def fake_export(*, video_path, events, output_dir, pre_roll, post_roll):
        exported.update(events=list(events))
        Path(output_dir, "highlight_001.mp4").write_bytes(b"test clip")

    monkeypatch.setattr(hoopal, "export_clips", fake_export)

    hoopal.main()

    assert len(exported["events"]) == 1
    assert exported["events"][0].frame_index == 1


def test_main_warns_when_sample_and_min_downward_frames_are_inconsistent(tmp_path, monkeypatch, capsys):
    """Raising --sample without lowering --min-downward-frames to match is the
    exact combination that caused this pipeline to miss real baskets before —
    nothing validates the pairing, so the CLI must at least surface it."""
    import sys

    import hoopal

    input_video = tmp_path / "input.mp4"
    input_video.touch()
    output_dir = tmp_path / "requested-output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "hoopal.py", "--input", str(input_video), "--output", str(output_dir),
            "--sample", "3", "--min-downward-frames", "2",
        ],
    )
    monkeypatch.setattr(
        hoopal,
        "get_video_info",
        lambda path: {"frame_count": 0, "fps": 10.0, "duration_seconds": 0.0},
    )
    monkeypatch.setattr(hoopal, "extract_frames", lambda path, sample_every_n: iter([]))
    monkeypatch.setattr(hoopal, "BasketDetector", lambda *, model_path, confidence: object())
    monkeypatch.setattr(hoopal, "export_clips", lambda **kwargs: [])

    hoopal.main()

    assert "Warning" in capsys.readouterr().out


def test_main_does_not_warn_when_sample_is_raised_and_min_downward_frames_is_lowered_to_match(
    tmp_path, monkeypatch, capsys
):
    """The inverse of the warning case: --min-downward-frames *was* lowered to
    compensate for a raised --sample, so this is the corrected, safe pairing
    and must not be flagged."""
    import sys

    import hoopal

    input_video = tmp_path / "input.mp4"
    input_video.touch()
    output_dir = tmp_path / "requested-output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "hoopal.py", "--input", str(input_video), "--output", str(output_dir),
            "--sample", "3", "--min-downward-frames", "1",
        ],
    )
    monkeypatch.setattr(
        hoopal,
        "get_video_info",
        lambda path: {"frame_count": 0, "fps": 10.0, "duration_seconds": 0.0},
    )
    monkeypatch.setattr(hoopal, "extract_frames", lambda path, sample_every_n: iter([]))
    monkeypatch.setattr(hoopal, "BasketDetector", lambda *, model_path, confidence: object())
    monkeypatch.setattr(hoopal, "export_clips", lambda **kwargs: [])

    hoopal.main()

    assert "Warning" not in capsys.readouterr().out


def test_main_does_not_warn_when_sample_and_min_downward_frames_are_consistent(tmp_path, monkeypatch, capsys):
    import sys

    import hoopal

    input_video = tmp_path / "input.mp4"
    input_video.touch()
    output_dir = tmp_path / "requested-output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "hoopal.py", "--input", str(input_video), "--output", str(output_dir),
            "--sample", "1", "--min-downward-frames", "2",
        ],
    )
    monkeypatch.setattr(
        hoopal,
        "get_video_info",
        lambda path: {"frame_count": 0, "fps": 10.0, "duration_seconds": 0.0},
    )
    monkeypatch.setattr(hoopal, "extract_frames", lambda path, sample_every_n: iter([]))
    monkeypatch.setattr(hoopal, "BasketDetector", lambda *, model_path, confidence: object())
    monkeypatch.setattr(hoopal, "export_clips", lambda **kwargs: [])

    hoopal.main()

    assert "Warning" not in capsys.readouterr().out
