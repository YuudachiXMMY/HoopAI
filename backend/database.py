"""SQLite access.

Three changes from the original worth knowing about:

1. The path comes from config, so the database can live on a mounted volume
   instead of inside the package directory. Previously it sat next to the
   source, which in a container means every image rebuild starts with an empty
   user table.

2. WAL mode and a busy timeout. The API writes from the request thread and the
   job worker writes from its own; the default rollback journal turns that into
   intermittent "database is locked" errors under exactly the load the app is
   for.

3. Connections are context-managed. The original closed by hand on the happy
   path only, so any exception between `get_connection()` and `close()` leaked
   the handle — and with SQLite a leaked write handle holds a lock.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from backend import config


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    """Yield a connection, committing on success and rolling back on error."""
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                failed_logins INTEGER NOT NULL DEFAULT 0,
                locked_until REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                video_path TEXT,
                clips_dir TEXT,
                basket_count INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """
        )

        # Every authorised read of a job is "this id, belonging to this user".
        # Without the composite index that is a scan once a class's worth of
        # jobs accumulates.
        conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_user ON jobs(user_id, created_at DESC)")

        # Merging several uploaded videos into one "game/event" groups their
        # jobs under one id; a job with no group is its own standalone game.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS game_groups (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """
        )

        # Clips are discovered lazily from clips_dir (see
        # backend/routers/video.py::_sync_clips) rather than written by the
        # pipeline worker, which has no DB access of its own. This table is
        # what makes a clip's display name — and a rename — durable across
        # that re-discovery, instead of being re-derived from the filename
        # every time.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS clips (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                display_name TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (job_id) REFERENCES jobs(id),
                UNIQUE (job_id, filename)
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_clips_job ON clips(job_id)")

        # A job with no group_id is its own standalone game; same add-if-missing
        # pattern as the users-table loop below, applied one table early so the
        # column exists before anything queries it.
        jobs_existing = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
        if "group_id" not in jobs_existing:
            conn.execute("ALTER TABLE jobs ADD COLUMN group_id TEXT REFERENCES game_groups(id)")

        # A database created before the lockout columns existed still has to
        # work. Doing it here keeps init_db the single schema entry point
        # rather than introducing a migration tool for two columns.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS verification_tokens (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at REAL NOT NULL,
                purpose TEXT NOT NULL DEFAULT 'signup',
                new_email TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )

        existing = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        for column, ddl in (
            ("failed_logins", "ALTER TABLE users ADD COLUMN failed_logins INTEGER NOT NULL DEFAULT 0"),
            ("locked_until", "ALTER TABLE users ADD COLUMN locked_until REAL"),
            ("verified", "ALTER TABLE users ADD COLUMN verified INTEGER NOT NULL DEFAULT 0"),
            ("display_name", "ALTER TABLE users ADD COLUMN display_name TEXT"),
            ("bio", "ALTER TABLE users ADD COLUMN bio TEXT"),
            ("notify_analysis_complete", "ALTER TABLE users ADD COLUMN notify_analysis_complete INTEGER NOT NULL DEFAULT 1"),
            ("notify_product_tips", "ALTER TABLE users ADD COLUMN notify_product_tips INTEGER NOT NULL DEFAULT 1"),
            ("notify_auto_download", "ALTER TABLE users ADD COLUMN notify_auto_download INTEGER NOT NULL DEFAULT 0"),
            ("private_by_default", "ALTER TABLE users ADD COLUMN private_by_default INTEGER NOT NULL DEFAULT 1"),
            ("totp_secret", "ALTER TABLE users ADD COLUMN totp_secret TEXT"),
            ("totp_enabled", "ALTER TABLE users ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 0"),
            ("totp_verify_failures", "ALTER TABLE users ADD COLUMN totp_verify_failures INTEGER NOT NULL DEFAULT 0"),
            ("totp_verify_locked_until", "ALTER TABLE users ADD COLUMN totp_verify_locked_until REAL"),
        ):
            if column not in existing:
                conn.execute(ddl)

        # Databases created before this file supported anything but signup
        # verification still need the two new columns — same reasoning as the
        # users-table loop above, just a second table.
        vt_existing = {row["name"] for row in conn.execute("PRAGMA table_info(verification_tokens)")}
        if "purpose" not in vt_existing:
            conn.execute("ALTER TABLE verification_tokens ADD COLUMN purpose TEXT NOT NULL DEFAULT 'signup'")
        if "new_email" not in vt_existing:
            conn.execute("ALTER TABLE verification_tokens ADD COLUMN new_email TEXT")
