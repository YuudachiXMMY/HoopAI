"""Grouping uploaded videos into "games" for Game Footage, and merging/splitting
them.

A standalone job is its own one-job game; `/video/games/merge` groups several
jobs (or already-grouped games) under one id, and `/video/games/{id}/split`
reverses that, either for specific member videos or for the whole group.
"""

from __future__ import annotations

import io

from tests.conftest import auth


def _upload(client, token, name="game.mp4", body=b"\0" * 4096):
    return client.post(
        "/video/upload",
        headers=auth(token),
        files={"file": (name, io.BytesIO(body), "video/mp4")},
    ).json()["job_id"]


def _games(client, token):
    response = client.get("/video/games", headers=auth(token))
    assert response.status_code == 200
    return response.json()


def _merge(client, token, job_ids):
    return client.post("/video/games/merge", headers=auth(token), json={"job_ids": job_ids})


def _split(client, token, game_id, job_ids=None):
    body = {"job_ids": job_ids} if job_ids is not None else {}
    return client.post(f"/video/games/{game_id}/split", headers=auth(token), json=body)


def _group_row_exists(game_id: str) -> bool:
    """Direct DB check that a `game_groups` row is actually gone.

    The split/merge response and a follow-up `/video/games` call both derive
    their view from `jobs`, which never queries `game_groups` itself — so a
    dropped `DELETE FROM game_groups` wouldn't show up in either of those,
    only here (or on a second split against the same now-orphaned id).
    """
    from backend.database import connection

    with connection() as conn:
        row = conn.execute("SELECT 1 FROM game_groups WHERE id = ?", (game_id,)).fetchone()
    return row is not None


def test_each_upload_starts_as_its_own_standalone_game(client, make_user):
    _, token = make_user()
    a = _upload(client, token)
    b = _upload(client, token)

    games = _games(client, token)
    assert {g["game_id"] for g in games} == {a, b}
    assert all(not g["is_group"] for g in games)
    assert all(len(g["jobs"]) == 1 for g in games)


def test_merging_two_games_produces_one_grouped_row(client, make_user):
    _, token = make_user()
    a = _upload(client, token)
    b = _upload(client, token)

    merged = _merge(client, token, [a, b])
    assert merged.status_code == 201
    body = merged.json()
    assert body["is_group"] is True
    assert {job["job_id"] for job in body["jobs"]} == {a, b}

    games = _games(client, token)
    assert len(games) == 1
    assert games[0]["game_id"] == body["game_id"]
    assert {job["job_id"] for job in games[0]["jobs"]} == {a, b}


def test_merge_requires_at_least_two_games(client, make_user):
    _, token = make_user()
    a = _upload(client, token)

    response = _merge(client, token, [a])
    assert response.status_code == 422


def test_merging_too_many_games_at_once_is_rejected(client, make_user, monkeypatch):
    """A job_ids list past MAX_JOBS_PER_USER must 422, not crash.

    Without a cap, len(job_ids) drives the size of a SQL `IN (...)` clause —
    sqlite3 raises an uncaught OperationalError ("too many SQL variables")
    well before a real user could ever have this many jobs to merge.
    """
    from backend import config

    monkeypatch.setattr(config, "MAX_JOBS_PER_USER", 3)
    _, token = make_user()

    response = _merge(client, token, [f"not-a-real-id-{i}" for i in range(10)])
    assert response.status_code == 422


def test_splitting_with_an_empty_job_ids_list_is_rejected(client, make_user):
    """`[]` is not treated the same as omitting job_ids (which dissolves the
    whole group) — it is ambiguous enough to reject outright."""
    _, token = make_user()
    a = _upload(client, token)
    b = _upload(client, token)
    group_id = _merge(client, token, [a, b]).json()["game_id"]

    response = _split(client, token, group_id, job_ids=[])
    assert response.status_code == 422

    games = _games(client, token)
    assert len(games) == 1
    assert games[0]["is_group"] is True


def test_merging_someone_elses_game_is_404(client, make_user):
    _, alice = make_user()
    _, bob = make_user()
    a = _upload(client, alice)
    b = _upload(client, alice)
    c = _upload(client, bob)

    response = _merge(client, bob, [a, c])
    assert response.status_code == 404

    # Alice's games must be untouched by Bob's failed attempt.
    games = _games(client, alice)
    assert len(games) == 2


def test_merging_an_already_grouped_game_pulls_in_its_whole_group(client, make_user):
    _, token = make_user()
    a = _upload(client, token)
    b = _upload(client, token)
    c = _upload(client, token)

    old_group_id = _merge(client, token, [a, b]).json()["game_id"]
    merged_again = _merge(client, token, [a, c])
    assert merged_again.status_code == 201

    games = _games(client, token)
    assert len(games) == 1
    assert {job["job_id"] for job in games[0]["jobs"]} == {a, b, c}
    # The old group's row must actually be deleted, not just invisible
    # through the jobs-derived listing above.
    assert not _group_row_exists(old_group_id)


def test_splitting_one_video_out_keeps_the_rest_grouped(client, make_user):
    _, token = make_user()
    a = _upload(client, token)
    b = _upload(client, token)
    c = _upload(client, token)
    group_id = _merge(client, token, [a, b, c]).json()["game_id"]

    response = _split(client, token, group_id, job_ids=[a])
    assert response.status_code == 200
    summaries = response.json()

    standalone = [g for g in summaries if not g["is_group"]]
    grouped = [g for g in summaries if g["is_group"]]
    assert {g["game_id"] for g in standalone} == {a}
    assert len(grouped) == 1
    assert {job["job_id"] for job in grouped[0]["jobs"]} == {b, c}

    games = _games(client, token)
    assert len(games) == 2


def test_splitting_down_to_one_remaining_job_dissolves_the_group(client, make_user):
    _, token = make_user()
    a = _upload(client, token)
    b = _upload(client, token)
    group_id = _merge(client, token, [a, b]).json()["game_id"]

    response = _split(client, token, group_id, job_ids=[a])
    assert response.status_code == 200
    summaries = response.json()

    assert all(not g["is_group"] for g in summaries)
    assert {g["game_id"] for g in summaries} == {a, b}

    games = _games(client, token)
    assert len(games) == 2
    assert all(not g["is_group"] for g in games)
    assert not _group_row_exists(group_id)


def test_splitting_with_no_job_ids_dissolves_the_whole_group(client, make_user):
    _, token = make_user()
    a = _upload(client, token)
    b = _upload(client, token)
    c = _upload(client, token)
    group_id = _merge(client, token, [a, b, c]).json()["game_id"]

    response = _split(client, token, group_id)
    assert response.status_code == 200
    summaries = response.json()
    assert len(summaries) == 3
    assert all(not g["is_group"] for g in summaries)

    games = _games(client, token)
    assert len(games) == 3
    assert all(not g["is_group"] for g in games)
    assert not _group_row_exists(group_id)


def test_splitting_someone_elses_game_is_404(client, make_user):
    _, alice = make_user()
    _, bob = make_user()
    a = _upload(client, alice)
    b = _upload(client, alice)
    group_id = _merge(client, alice, [a, b]).json()["game_id"]

    response = _split(client, bob, group_id)
    assert response.status_code == 404

    games = _games(client, alice)
    assert len(games) == 1
    assert games[0]["is_group"] is True


def test_splitting_a_standalone_game_id_is_404(client, make_user):
    _, token = make_user()
    a = _upload(client, token)

    response = _split(client, token, a)
    assert response.status_code == 404


def test_splitting_a_real_job_not_in_this_group_is_404(client, make_user):
    """`c` is a real job the caller owns, but it is not a member of `group_id`
    — the membership check (`requested <= member_ids`) must still reject it,
    not just an id that doesn't exist or belongs to someone else."""
    _, token = make_user()
    a = _upload(client, token)
    b = _upload(client, token)
    c = _upload(client, token)
    group_id = _merge(client, token, [a, b]).json()["game_id"]

    response = _split(client, token, group_id, job_ids=[c])
    assert response.status_code == 404

    games = _games(client, token)
    assert len(games) == 2
    assert any(g["is_group"] and {j["job_id"] for j in g["jobs"]} == {a, b} for g in games)
    assert any(not g["is_group"] and g["game_id"] == c for g in games)


def test_splitting_too_many_job_ids_at_once_is_rejected(client, make_user, monkeypatch):
    """Mirrors test_merging_too_many_games_at_once_is_rejected: split's own
    cap (video.py's `len(body.job_ids) > config.MAX_JOBS_PER_USER` check) must
    also reject an oversized list before it can drive an `IN (...)` clause."""
    from backend import config

    monkeypatch.setattr(config, "MAX_JOBS_PER_USER", 3)
    _, token = make_user()

    response = _split(
        client, token, "not-a-real-group", job_ids=[f"not-a-real-id-{i}" for i in range(10)]
    )
    assert response.status_code == 422
