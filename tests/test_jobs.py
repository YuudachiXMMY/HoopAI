"""`_run_pipeline`'s contract with the `hoopal.py` subprocess it shells out to.

Nothing previously asserted that `backend/jobs.py` actually forwards
`config.FRAME_SAMPLE` / `config.MIN_DOWNWARD_FRAMES` to the subprocess argv a
particular flag name — a rename or dropped argument on either side would only
surface once a real job ran against real weights and video.
"""

from __future__ import annotations

import subprocess

from backend import config, jobs


def _fake_completed(returncode: int = 0) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout="", stderr="")


def test_run_pipeline_forwards_sample_and_min_downward_frames(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FRAME_SAMPLE", 7)
    monkeypatch.setattr(config, "MIN_DOWNWARD_FRAMES", 5)
    monkeypatch.setattr(jobs, "_set_status", lambda *a, **k: None)

    captured = {}

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        return _fake_completed(returncode=0)

    monkeypatch.setattr(jobs.subprocess, "run", fake_run)

    jobs._run_pipeline("job-1", "input.mp4", str(tmp_path))

    argv = captured["argv"]
    assert "--sample" in argv
    assert argv[argv.index("--sample") + 1] == "7"
    assert "--min-downward-frames" in argv
    assert argv[argv.index("--min-downward-frames") + 1] == "5"


def test_run_pipeline_passes_job_timeout_seconds_to_subprocess(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "JOB_TIMEOUT_SECONDS", 1234)
    monkeypatch.setattr(jobs, "_set_status", lambda *a, **k: None)

    captured = {}

    def fake_run(argv, **kwargs):
        captured["timeout"] = kwargs.get("timeout")
        return _fake_completed(returncode=0)

    monkeypatch.setattr(jobs.subprocess, "run", fake_run)

    jobs._run_pipeline("job-1", "input.mp4", str(tmp_path))

    assert captured["timeout"] == 1234


def test_run_pipeline_reports_error_status_on_nonzero_exit(tmp_path, monkeypatch):
    """A `ValueError` from a misconfigured `--min-downward-frames` (see
    events/scoring_event.py) exits non-zero; confirm that is surfaced as a job
    error rather than swallowed as a successful, zero-basket run."""
    statuses = []
    monkeypatch.setattr(jobs, "_set_status", lambda job_id, status, **f: statuses.append((status, f)))
    monkeypatch.setattr(jobs.subprocess, "run", lambda argv, **kwargs: _fake_completed(returncode=1))

    jobs._run_pipeline("job-1", "input.mp4", str(tmp_path))

    assert statuses[-1][0] == "error"
