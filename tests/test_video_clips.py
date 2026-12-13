"""Clip display names: default "<upload date/time> #<sequence>" naming, and
user renaming.

Clips have no row of their own until something first lists them — the pipeline
worker has no DB access (see jobs.py), so `get_results` is where a disk file
first becomes a `clips` row. These tests drive that path directly rather than
through the real pipeline, which is disabled in tests (HOOPAI_JOB_WORKERS=0).
"""

from __future__ import annotations

import io
import re

import pytest

from tests.conftest import auth


def _upload(client, token, name="game.mp4", body=b"\0" * 4096):
    return client.post(
        "/video/upload",
        headers=auth(token),
        files={"file": (name, io.BytesIO(body), "video/mp4")},
    )


def _finish_job_with_clips(job_id: str, clip_names: list[str]) -> None:
    """Mark a job done and drop clip files into its highlights directory.

    Mirrors what the real pipeline does on success (see jobs.py::_run_pipeline)
    without actually running ffmpeg/YOLO.
    """
    from backend import config
    from backend.database import connection

    clips_dir = config.HIGHLIGHTS_DIR / job_id
    clips_dir.mkdir(parents=True, exist_ok=True)
    for name in clip_names:
        (clips_dir / name).write_bytes(b"clip")

    with connection() as conn:
        conn.execute(
            "UPDATE jobs SET status = 'done', basket_count = ? WHERE id = ?",
            (len(clip_names), job_id),
        )


NAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2} #(\d+)$")


def test_clips_get_a_default_name_from_upload_time_and_sequence(client, make_user):
    _, token = make_user()
    job_id = _upload(client, token).json()["job_id"]
    _finish_job_with_clips(job_id, ["basket_001.mp4", "basket_002.mp4"])

    result = client.get(f"/video/results/{job_id}", headers=auth(token))
    assert result.status_code == 200
    clips = result.json()["clips"]
    assert len(clips) == 2

    for clip in clips:
        assert set(clip) == {"id", "filename", "display_name", "sequence"}
        assert NAME_RE.match(clip["display_name"]), clip["display_name"]

    assert [clip["sequence"] for clip in clips] == [1, 2]
    assert [int(NAME_RE.match(clip["display_name"]).group(1)) for clip in clips] == [1, 2]
    assert [clip["filename"] for clip in clips] == ["basket_001.mp4", "basket_002.mp4"]
    # Every clip from the same upload shares the same date/time prefix.
    assert clips[0]["display_name"].rsplit(" #", 1)[0] == clips[1]["display_name"].rsplit(" #", 1)[0]


def test_re_fetching_results_does_not_duplicate_or_reset_clips(client, make_user):
    _, token = make_user()
    job_id = _upload(client, token).json()["job_id"]
    _finish_job_with_clips(job_id, ["basket_001.mp4"])

    first = client.get(f"/video/results/{job_id}", headers=auth(token)).json()
    clip_id = first["clips"][0]["id"]

    client.patch(
        f"/video/clips/{clip_id}",
        headers=auth(token),
        json={"display_name": "My favorite dunk"},
    )

    second = client.get(f"/video/results/{job_id}", headers=auth(token)).json()
    assert len(second["clips"]) == 1
    assert second["clips"][0]["id"] == clip_id
    assert second["clips"][0]["display_name"] == "My favorite dunk"


def test_concurrent_requests_do_not_duplicate_or_crash_on_sync(client, make_user):
    """Genuinely overlapping GET /video/results/{job_id} requests against a
    job whose clips were just dropped on disk, with no `clips` rows yet, must
    not duplicate a row or 500 — this is the actual race `_sync_clips`'s
    `INSERT OR IGNORE` (see its comment in video.py) exists to survive.
    `test_re_fetching_results_does_not_duplicate_or_reset_clips` above calls
    the same endpoint twice *sequentially*: by the second call every filename
    is already `known`, so it never reaches the insert statement at all and
    would not catch a regression back to a plain `INSERT`. This drives real
    concurrent requests (via a barrier, to maximize the chance they overlap)
    instead.
    """
    import threading

    from backend.database import connection

    _, token = make_user()
    job_id = _upload(client, token).json()["job_id"]
    clip_names = [f"basket_{i:03d}.mp4" for i in range(5)]
    _finish_job_with_clips(job_id, clip_names)

    thread_count = 8
    barrier = threading.Barrier(thread_count)
    statuses: list[int] = [0] * thread_count
    errors: list[BaseException] = []

    def _fetch(index: int) -> None:
        try:
            barrier.wait()
            response = client.get(f"/video/results/{job_id}", headers=auth(token))
            statuses[index] = response.status_code
        except BaseException as exc:  # noqa: BLE001 - surfaced via `errors` below
            errors.append(exc)

    threads = [threading.Thread(target=_fetch, args=(i,)) for i in range(thread_count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors
    assert all(status == 200 for status in statuses)

    with connection() as conn:
        rows = conn.execute("SELECT filename FROM clips WHERE job_id = ?", (job_id,)).fetchall()
    filenames = [row["filename"] for row in rows]
    assert len(filenames) == len(set(filenames)) == len(clip_names)


def test_renaming_a_clip_persists(client, make_user):
    _, token = make_user()
    job_id = _upload(client, token).json()["job_id"]
    _finish_job_with_clips(job_id, ["basket_001.mp4"])

    clip_id = client.get(f"/video/results/{job_id}", headers=auth(token)).json()["clips"][0]["id"]

    renamed = client.patch(
        f"/video/clips/{clip_id}",
        headers=auth(token),
        json={"display_name": "Buzzer beater"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["display_name"] == "Buzzer beater"

    refetched = client.get(f"/video/results/{job_id}", headers=auth(token)).json()
    assert refetched["clips"][0]["display_name"] == "Buzzer beater"


@pytest.mark.parametrize("bad_name", ["", "   "])
def test_renaming_to_an_empty_name_is_rejected(client, make_user, bad_name):
    _, token = make_user()
    job_id = _upload(client, token).json()["job_id"]
    _finish_job_with_clips(job_id, ["basket_001.mp4"])
    clip_id = client.get(f"/video/results/{job_id}", headers=auth(token)).json()["clips"][0]["id"]

    response = client.patch(
        f"/video/clips/{clip_id}",
        headers=auth(token),
        json={"display_name": bad_name},
    )
    assert response.status_code == 422


def test_renaming_someone_elses_clip_is_404(client, make_user):
    _, alice = make_user()
    _, bob = make_user()
    job_id = _upload(client, alice).json()["job_id"]
    _finish_job_with_clips(job_id, ["basket_001.mp4"])
    clip_id = client.get(f"/video/results/{job_id}", headers=auth(alice)).json()["clips"][0]["id"]

    stolen = client.patch(
        f"/video/clips/{clip_id}",
        headers=auth(bob),
        json={"display_name": "Stolen name"},
    )
    assert stolen.status_code == 404

    untouched = client.get(f"/video/results/{job_id}", headers=auth(alice)).json()
    assert untouched["clips"][0]["display_name"] != "Stolen name"


def test_renaming_a_nonexistent_clip_is_404(client, make_user):
    _, token = make_user()
    response = client.patch(
        "/video/clips/11111111-2222-3333-4444-555555555555",
        headers=auth(token),
        json={"display_name": "Anything"},
    )
    assert response.status_code == 404
