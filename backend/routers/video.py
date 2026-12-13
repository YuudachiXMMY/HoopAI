"""Video upload, job status, and clip download.

THE AUTHORISATION BUG THIS FILE WAS REWRITTEN TO FIX

`get_results` used to open with:

    get_user_from_token(authorization)

— the return value discarded — and then look the job up by id alone. The call
reads like an authorisation check and is not one: it proves the caller holds
*a* valid token, never that the job belongs to them. Job ids are UUID4 and so
not guessable, but "unguessable identifier" is a speed bump, not an access
control: ids appear in URLs, in screenshots, in the shared-laptop browser
history of a classroom. Any student with any account could read any other
student's results by quoting one.

Every handler below therefore takes `user_id` from `CurrentUser` and puts it in
the WHERE clause. The pattern to preserve: the dependency returns an id and the
query uses it. A handler that calls the dependency and ignores what it returns
is the bug, re-introduced.
"""

from __future__ import annotations

import logging
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend import config, jobs
from backend.database import connection
from backend.security import CurrentUser

log = logging.getLogger("hoopai.video")

router = APIRouter()


class UploadAccepted(BaseModel):
    job_id: str
    status: str


class ClipInfo(BaseModel):
    id: str
    filename: str
    display_name: str
    sequence: int


class JobResult(BaseModel):
    job_id: str
    status: str
    basket_count: int
    clips: list[ClipInfo]
    error: str | None
    queue_position: int | None = None  # only set when status is 'pending'


def _safe_suffix(filename: str | None) -> str:
    """Return a vetted extension, or reject the upload.

    The original built its path as `UPLOAD_DIR / f"{job_id}_{file.filename}"`
    with the client-supplied name interpolated raw. `Path.__truediv__` does not
    sanitise, and `..` segments resolve, so a filename of
    `../../../../etc/cron.d/x` escaped the upload directory entirely — the
    `{job_id}_` prefix only renames the first segment, it does not anchor the
    rest. The stored name here is the job UUID plus an allow-listed extension;
    nothing the client sent reaches the filesystem.
    """
    suffix = Path(filename or "").suffix.lower()
    if suffix not in config.ALLOWED_VIDEO_EXTENSIONS:
        allowed = ", ".join(sorted(config.ALLOWED_VIDEO_EXTENSIONS))
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type. Allowed extensions: {allowed}",
        )
    return suffix


async def _store_upload(upload: UploadFile, destination: Path) -> None:
    """Stream the body to disk, aborting past MAX_UPLOAD_BYTES.

    The original was `content = await file.read()` — the entire upload into
    memory before a single byte hit disk, with no ceiling. A phone video is
    routinely over a gigabyte, and the container has a memory limit; the first
    large upload was an OOM kill of the API for every user at once.

    Content-Length is not consulted: it is client-supplied and a chunked
    request need not send one. Counting what actually arrives is the only
    figure that cannot be lied about.
    """
    written = 0
    try:
        with destination.open("wb") as sink:
            while chunk := await upload.read(1024 * 1024):
                written += len(chunk)
                if written > config.MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        # Literal 413 rather than a `status.` name: Starlette
                        # renamed the constant (REQUEST_ENTITY_TOO_LARGE →
                        # CONTENT_TOO_LARGE) and the requirements pin only a
                        # lower bound, so either name is a version trap.
                        status_code=413,
                        detail=f"Video exceeds the {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
                    )
                sink.write(chunk)
        # An empty upload is not a video, and accepting it is free storage and
        # a free jobs row for the sender. Checked after the stream rather than
        # from Content-Length, which is client-supplied.
        if written < config.MIN_UPLOAD_BYTES:
            raise HTTPException(
                status_code=400,
                detail="That file is empty or too small to be a video.",
            )
    except BaseException:
        # Includes the 413 and the 400 above. Without this the rejected upload
        # stays on disk, so "too large" becomes a way to fill the volume for
        # free.
        destination.unlink(missing_ok=True)
        raise


@router.post("/upload", response_model=UploadAccepted, status_code=status.HTTP_202_ACCEPTED)
async def upload_video(user_id: CurrentUser, file: UploadFile = File(...)) -> UploadAccepted:
    suffix = _safe_suffix(file.filename)

    # Per-user ceiling on stored jobs, checked BEFORE a byte is written.
    #
    # Without it the cheap attack beats the expensive one: there is no minimum
    # size, so a 0-byte .mp4 costs the attacker nothing, never fills the queue
    # (it drains in milliseconds, so the 429 never fires), and still creates a
    # jobs row plus a highlights/<uuid>/ directory every time. A loop of those
    # is inode exhaustion on /var/lib/docker — the filesystem shared with the
    # public site and six other applications — and signup is open to anyone.
    with connection() as conn:
        held = conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE user_id = ?", (user_id,)
        ).fetchone()["n"]
    if held >= config.MAX_JOBS_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"You already have {held} videos stored (limit {config.MAX_JOBS_PER_USER}). "
                "Ask an instructor to clear some before uploading more."
            ),
        )

    job_id = str(uuid.uuid4())
    video_path = config.UPLOAD_DIR / f"{job_id}{suffix}"
    clips_dir = config.HIGHLIGHTS_DIR / job_id

    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    # The clips directory is created AFTER the upload succeeds. Creating it
    # first meant every rejected upload — oversized, empty, wrong type — still
    # left an empty directory behind, so the reject paths were themselves a way
    # to consume inodes for free.
    await _store_upload(file, video_path)
    clips_dir.mkdir(parents=True, exist_ok=True)

    with connection() as conn:
        conn.execute(
            "INSERT INTO jobs (id, user_id, status, video_path, clips_dir) VALUES (?, ?, 'pending', ?, ?)",
            (job_id, user_id, str(video_path), str(clips_dir)),
        )

    try:
        jobs.submit(job_id, str(video_path), str(clips_dir))
    except jobs.QueueFull:
        # Refuse loudly rather than queue without bound. See the header comment
        # in jobs.py for why the bound exists at all.
        with connection() as conn:
            conn.execute(
                "UPDATE jobs SET status = 'error', error = ? WHERE id = ?",
                ("Server busy — not accepted.", job_id),
            )
        video_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many videos are being processed right now. Please try again in a few minutes.",
            headers={"Retry-After": "120"},
        ) from None

    log.info("job %s queued by user %s", job_id, user_id)
    return UploadAccepted(job_id=job_id, status="pending")


def _load_owned_job(job_id: str, user_id: int):
    """Fetch a job belonging to this user, or 404.

    404 rather than 403 for a job owned by someone else: a 403 would confirm
    the id exists, which is the enumeration oracle the ownership check is here
    to remove.
    """
    with connection() as conn:
        job = conn.execute(
            "SELECT * FROM jobs WHERE id = ? AND user_id = ?",
            (job_id, user_id),
        ).fetchone()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return job


def _queue_position(job_id: str) -> int | None:
    """Return how many pending jobs are ahead of this one, or None if not pending."""
    with connection() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS n FROM jobs
            WHERE status = 'pending'
              AND created_at <= (SELECT created_at FROM jobs WHERE id = ?)
              AND id != ?
            """,
            (job_id, job_id),
        ).fetchone()
    return row["n"] + 1 if row else None


def _sync_clips(conn: sqlite3.Connection, job: sqlite3.Row) -> list[ClipInfo]:
    """Ensure every clip file on disk has a row in `clips`, then return them all.

    The pipeline worker has no DB access of its own (see jobs.py), so a clip
    file does not get a durable identity — and so cannot be renamed — until
    something that already holds a connection discovers it. This is that
    discovery point: called from every read of a finished job's clips, it is
    idempotent (a filename already known keeps its row, including any rename)
    and assigns new filenames the next sequence number after however many this
    job already has.
    """
    existing = conn.execute(
        "SELECT * FROM clips WHERE job_id = ? ORDER BY sequence", (job["id"],)
    ).fetchall()
    known = {row["filename"] for row in existing}
    next_sequence = max((row["sequence"] for row in existing), default=0) + 1

    try:
        upload_time = datetime.strptime(str(job["created_at"]), "%Y-%m-%d %H:%M:%S")
        timestamp_label = upload_time.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        timestamp_label = str(job["created_at"])

    on_disk = sorted(path.name for path in Path(job["clips_dir"]).glob("*.mp4"))
    for filename in on_disk:
        if filename in known:
            continue
        # OR IGNORE, not a plain INSERT: two concurrent requests for the same
        # just-finished job (e.g. useJobDetails' poll and GameDetailView's own
        # fetch, in two tabs) can both see this filename as unknown and both
        # reach here. A plain INSERT would have the loser raise
        # sqlite3.IntegrityError against the UNIQUE(job_id, filename)
        # constraint — rolled back by connection() and re-raised as an
        # uncaught 500 for an otherwise-legitimate request. OR IGNORE makes
        # the loser a no-op instead; the trailing SELECT below picks up
        # whichever row actually won.
        conn.execute(
            "INSERT OR IGNORE INTO clips (id, job_id, filename, display_name, sequence) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), job["id"], filename, f"{timestamp_label} #{next_sequence}", next_sequence),
        )
        next_sequence += 1

    rows = conn.execute(
        "SELECT * FROM clips WHERE job_id = ? ORDER BY sequence", (job["id"],)
    ).fetchall()
    return [
        ClipInfo(id=row["id"], filename=row["filename"], display_name=row["display_name"], sequence=row["sequence"])
        for row in rows
    ]


@router.get("/results/{job_id}", response_model=JobResult)
def get_results(job_id: str, user_id: CurrentUser) -> JobResult:
    job = _load_owned_job(job_id, user_id)

    clips: list[ClipInfo] = []
    if job["status"] == "done" and job["clips_dir"]:
        with connection() as conn:
            clips = _sync_clips(conn, job)

    queue_position = _queue_position(job_id) if job["status"] == "pending" else None

    return JobResult(
        job_id=job_id,
        status=job["status"],
        basket_count=job["basket_count"],
        clips=clips,
        error=job["error"],
        queue_position=queue_position,
    )


@router.get("/results/{job_id}/clips/{clip_name}")
def download_clip(job_id: str, clip_name: str, user_id: CurrentUser) -> FileResponse:
    """Serve one clip to the student who produced it.

    The original listed clip names and provided no way to fetch them, so the
    obvious next step would have been a static mount over the highlights
    directory — which is every job's output, served to anyone, with no owner
    check. Routing downloads through here keeps the ownership check on the path
    that matters.
    """
    job = _load_owned_job(job_id, user_id)

    # `clip_name` is a path segment from the URL and is treated as hostile:
    # FastAPI does not decode `%2e%2e%2f` into a traversal for a non-path
    # converter, but the resolve-and-compare below is what makes that a
    # property of this handler rather than of the router's current behaviour.
    clips_dir = Path(job["clips_dir"]).resolve()
    target = (clips_dir / clip_name).resolve()
    if not target.is_relative_to(clips_dir) or target.suffix.lower() != ".mp4" or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")

    return FileResponse(target, media_type="video/mp4", filename=target.name)


class ClipRenameRequest(BaseModel):
    display_name: str


@router.patch("/clips/{clip_id}", response_model=ClipInfo)
def rename_clip(clip_id: str, body: ClipRenameRequest, user_id: CurrentUser) -> ClipInfo:
    """Rename a clip the caller owns.

    Ownership is checked by joining through `jobs` rather than trusting the
    clip id alone — same reasoning as `_load_owned_job`: an unguessable id is
    not an access control, and a 404 here must not reveal whether the id
    belongs to someone else or doesn't exist at all.
    """
    display_name = body.display_name.strip()
    if not display_name:
        # Literal 422, not `status.HTTP_422_UNPROCESSABLE_ENTITY`: Starlette
        # renamed that constant too (see the 413 comment in _store_upload
        # above for the same trap with the same fix).
        raise HTTPException(status_code=422, detail="Name cannot be empty.")
    if len(display_name) > 200:
        raise HTTPException(status_code=422, detail="Name is too long.")

    with connection() as conn:
        row = conn.execute(
            """
            SELECT clips.* FROM clips
            JOIN jobs ON jobs.id = clips.job_id
            WHERE clips.id = ? AND jobs.user_id = ?
            """,
            (clip_id, user_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")

        conn.execute("UPDATE clips SET display_name = ? WHERE id = ?", (display_name, clip_id))

    return ClipInfo(id=clip_id, filename=row["filename"], display_name=display_name, sequence=row["sequence"])


def _bare_job_result(row: sqlite3.Row) -> JobResult:
    """A JobResult from a jobs row alone, with no clip listing.

    Used wherever a job appears as a *member* of something (the jobs list, a
    game summary) rather than as the thing being inspected directly — clips
    are only ever globbed/synced by `get_results`, on purpose: doing it here
    too would mean every `/video/jobs` and `/video/games` poll re-globs every
    finished job's clips_dir for data the caller didn't ask for.
    """
    return JobResult(
        job_id=row["id"],
        status=row["status"],
        basket_count=row["basket_count"],
        clips=[],
        error=row["error"],
    )


@router.get("/jobs", response_model=list[JobResult])
def list_jobs(user_id: CurrentUser) -> list[JobResult]:
    """This user's jobs, newest first."""
    with connection() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
            (user_id,),
        ).fetchall()

    return [_bare_job_result(row) for row in rows]


class GameSummary(BaseModel):
    game_id: str
    is_group: bool
    jobs: list[JobResult]
    basket_count: int
    status: str
    created_at: str


def _placeholders(count: int) -> str:
    """`?,?,?` for an `IN (...)` clause of `count` bound parameters.

    Only ever fed a literal count, never a value — the values themselves are
    always bound separately, never interpolated into the SQL text.
    """
    return ",".join("?" * count)


def _aggregate_status(members: list[sqlite3.Row]) -> str:
    """One status for a group of jobs: the least-finished member wins.

    A merged game should read as still-processing for as long as any of its
    videos is, and as errored if any of them failed — "done" only once every
    member actually is.
    """
    statuses = {row["status"] for row in members}
    for candidate in ("error", "processing", "pending"):
        if candidate in statuses:
            return candidate
    return "done"


def _game_summary(game_id: str, is_group: bool, members: list[sqlite3.Row]) -> GameSummary:
    return GameSummary(
        game_id=game_id,
        is_group=is_group,
        jobs=[_bare_job_result(row) for row in members],
        basket_count=sum(row["basket_count"] for row in members),
        status=_aggregate_status(members),
        created_at=str(min(row["created_at"] for row in members)),
    )


@router.get("/games", response_model=list[GameSummary])
def list_games(user_id: CurrentUser) -> list[GameSummary]:
    """This user's games, newest first: one row per standalone job or merged group."""
    with connection() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
            (user_id,),
        ).fetchall()

    groups: dict[str, list[sqlite3.Row]] = {}
    order: list[str] = []
    for row in rows:
        key = row["group_id"] or row["id"]
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(row)

    return [_game_summary(key, groups[key][0]["group_id"] is not None, groups[key]) for key in order]


class MergeRequest(BaseModel):
    # min_length=2 rejects an obviously-too-short request at the schema layer,
    # before the handler's own post-dedup `len(job_ids) < 2` check (still
    # needed: two distinct ids that dedup to one — e.g. ["a", "a"] — pass this
    # schema check but must still 422).
    job_ids: Annotated[list[str], Field(min_length=2)]


@router.post("/games/merge", response_model=GameSummary, status_code=status.HTTP_201_CREATED)
def merge_games(body: MergeRequest, user_id: CurrentUser) -> GameSummary:
    """Merge several games into one.

    Merging a game that is already part of a group pulls in that group's
    *other* members too, not just the id the caller passed — otherwise merging
    A (already grouped with B) into C would silently strand B in a
    now-orphaned group of one.
    """
    job_ids = list(dict.fromkeys(body.job_ids))
    if len(job_ids) < 2:
        raise HTTPException(status_code=422, detail="Select at least two games to merge.")
    # No one legitimately has more jobs than this ceiling (see MAX_JOBS_PER_USER
    # in upload_video), so a list past it is a hostile request, not a real one.
    # Unbounded, `len(job_ids)` drives the size of the `IN (...)` clause below —
    # sqlite3 raises an uncaught OperationalError ("too many SQL variables")
    # well before that, turning an oversized body into a 500.
    if len(job_ids) > config.MAX_JOBS_PER_USER:
        raise HTTPException(status_code=422, detail="Too many games selected to merge at once.")

    with connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM jobs WHERE user_id = ? AND id IN ({_placeholders(len(job_ids))})",
            (user_id, *job_ids),
        ).fetchall()
        if len(rows) != len(job_ids):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or more games were not found.")

        all_job_ids = {row["id"] for row in rows}
        old_group_ids = {row["group_id"] for row in rows if row["group_id"]}
        if old_group_ids:
            extra = conn.execute(
                f"SELECT id FROM jobs WHERE user_id = ? AND group_id IN ({_placeholders(len(old_group_ids))})",
                (user_id, *old_group_ids),
            ).fetchall()
            all_job_ids.update(row["id"] for row in extra)

        new_group_id = str(uuid.uuid4())
        conn.execute("INSERT INTO game_groups (id, user_id) VALUES (?, ?)", (new_group_id, user_id))

        member_placeholders = _placeholders(len(all_job_ids))
        conn.execute(
            f"UPDATE jobs SET group_id = ? WHERE user_id = ? AND id IN ({member_placeholders})",
            (new_group_id, user_id, *all_job_ids),
        )

        if old_group_ids:
            conn.execute(
                f"DELETE FROM game_groups WHERE user_id = ? AND id IN ({_placeholders(len(old_group_ids))})",
                (user_id, *old_group_ids),
            )

        # Redundant with the WHERE user_id = ? gates every write above already
        # passed through — kept anyway so this read can never silently become
        # cross-user just because some future code path starts writing
        # jobs.group_id without that same gate.
        members = conn.execute(
            f"SELECT * FROM jobs WHERE user_id = ? AND id IN ({member_placeholders})",
            (user_id, *all_job_ids),
        ).fetchall()

    return _game_summary(new_group_id, True, members)


class SplitRequest(BaseModel):
    # `None` (the field omitted) means "dissolve the whole group". An
    # explicit `[]` is deliberately rejected rather than treated the same
    # way — because the two are not obviously the same request and silently
    # picking one reading would be a surprise either way. min_length=1 pushes
    # that rejection to the schema layer; the handler's own `len(...) > ...`
    # cap check still runs afterward (Field's max can't reference the runtime
    # `config.MAX_JOBS_PER_USER` value as cleanly as the existing check does).
    job_ids: Annotated[list[str], Field(min_length=1)] | None = None


@router.post("/games/{game_id}/split", response_model=list[GameSummary])
def split_game(game_id: str, body: SplitRequest, user_id: CurrentUser) -> list[GameSummary]:
    """Split one or more videos back out of a merged game.

    With `job_ids` given, only those videos are detached and the rest stay
    merged; omitted, the whole group is dissolved. Either way, a group left
    with one member is not a group — it dissolves too, same as if it had
    never been merged.
    """
    if body.job_ids is not None:
        # The empty-list case is already rejected by SplitRequest's own
        # min_length=1 before the handler runs; only the cap needs a check here.
        if len(body.job_ids) > config.MAX_JOBS_PER_USER:
            raise HTTPException(status_code=422, detail="Too many videos selected to split at once.")

    with connection() as conn:
        group = conn.execute(
            "SELECT * FROM game_groups WHERE id = ? AND user_id = ?", (game_id, user_id)
        ).fetchone()
        if group is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found.")

        members = conn.execute(
            "SELECT * FROM jobs WHERE group_id = ? AND user_id = ?", (game_id, user_id)
        ).fetchall()
        member_ids = {row["id"] for row in members}

        if body.job_ids:
            requested = set(body.job_ids)
            if not requested <= member_ids:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="One or more games were not found in this group.",
                )
            to_detach = requested
        else:
            to_detach = member_ids

        conn.execute(
            f"UPDATE jobs SET group_id = NULL WHERE user_id = ? AND id IN ({_placeholders(len(to_detach))})",
            (user_id, *to_detach),
        )

        remaining = conn.execute(
            "SELECT * FROM jobs WHERE group_id = ? AND user_id = ?", (game_id, user_id)
        ).fetchall()
        if len(remaining) <= 1:
            # A group of one is not a group: the last member dissolves too,
            # and joins the response as its own standalone game rather than
            # silently vanishing from it.
            for row in remaining:
                conn.execute("UPDATE jobs SET group_id = NULL WHERE id = ?", (row["id"],))
            conn.execute("DELETE FROM game_groups WHERE id = ?", (game_id,))
            to_detach = to_detach | {row["id"] for row in remaining}
            remaining = []

        # See the matching comment in merge_games: redundant with the gates
        # already applied above, kept so this read can't silently go
        # cross-user if a future code path ever writes jobs.group_id without
        # the same user_id check.
        detached = conn.execute(
            f"SELECT * FROM jobs WHERE user_id = ? AND id IN ({_placeholders(len(to_detach))})",
            (user_id, *to_detach),
        ).fetchall()

    summaries = [_game_summary(row["id"], False, [row]) for row in detached]
    if remaining:
        summaries.append(_game_summary(game_id, True, remaining))
    return summaries
