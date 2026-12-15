<!-- Generated: 2026-12-05 | Files scanned: 2 | Token estimate: ~400 -->

# Data — SQLite schema & filesystem layout

Store: SQLite file at `config.DB_PATH` (default `backend/hoopai.db`,
override `HOOPAI_DB_PATH` — set to a mounted volume in the container so a
rebuild doesn't wipe users). WAL mode + 30s busy timeout + FK enforcement on
every connection (`backend/database.py::connection()`).

No migration tool — `init_db()` (backend/database.py:48) is the single
schema entry point, re-run on every boot. Additive column changes are
guarded by `PRAGMA table_info` checks, not a version table.

## Tables

```
users
  id              INTEGER PK AUTOINCREMENT
  email           TEXT UNIQUE NOT NULL
  password_hash   TEXT NOT NULL            -- argon2id, see backend/security.py
  failed_logins   INTEGER NOT NULL DEFAULT 0
  locked_until    REAL                     -- epoch seconds; added via ALTER TABLE
  verified        INTEGER NOT NULL DEFAULT 0  -- added via ALTER TABLE
  created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP

jobs
  id              TEXT PK                  -- uuid4, set by video.upload_video
  user_id         INTEGER NOT NULL  FK → users.id
  status          TEXT NOT NULL DEFAULT 'pending'   -- pending|processing|done|error
  video_path      TEXT
  clips_dir       TEXT
  basket_count    INTEGER NOT NULL DEFAULT 0
  error           TEXT
  created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
  INDEX idx_jobs_user (user_id, created_at DESC)   -- every read is "this id for this user"

verification_tokens
  token           TEXT PK                  -- secrets.token_urlsafe(32)
  user_id         INTEGER NOT NULL  FK → users.id ON DELETE CASCADE
  expires_at      REAL NOT NULL            -- epoch seconds, 24h TTL
```

## Filesystem (not DB, but equally "data")

```
config.UPLOAD_DIR/<job_id><ext>          raw upload, server-chosen name only
                                          (client filename never touches the path — see backend.md)
config.HIGHLIGHTS_DIR/<job_id>/*.mp4     exported clips, one per scoring event
data/models/basketball.pt                YOLOv8 weights — gitignored, NOT in repo,
                                          loaded via pickle (torch.load) — integrity-check
                                          with BasketDetector(expected_sha256=...)
```

## Relationships

```
users 1 ──── N jobs                (jobs.user_id → users.id)
users 1 ──── N verification_tokens (ON DELETE CASCADE)
jobs  1 ──── N clip files           (clips_dir, not FK — filesystem glob at read time)
```

Row→response mapping lives in [backend.md](backend.md) (`JobResult`, `TokenResponse`).
