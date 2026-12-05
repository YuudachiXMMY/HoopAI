<!-- Generated: 2026-12-05 | Files scanned: 27 | Token estimate: ~450 -->

# HoopAI — System Architecture

Two independent systems sharing one repo: a deployed API service and a CV
batch pipeline the service shells out to per job. No shared package between
them — the only link is a subprocess call and a file path convention.

```
┌────────────────────────────────────────────────────────────┐
│ backend/  — FastAPI service (uvicorn backend.main:app)      │
│                                                               │
│  routers/auth.py  ──signup/login/verify──▶ security.py      │
│  routers/video.py ──upload/results/clips──▶ jobs.py         │
│       │                                        │             │
│       └───────────── database.py (SQLite) ─────┘             │
│                                                               │
│  jobs.py: bounded Queue + 1..N worker thread(s)              │
│       └─ subprocess: `python hoopal.py --input ... --output` │
└───────────────────────────┬────────────────────────────────┘
                             │ spawns one process per job
                             ▼
┌────────────────────────────────────────────────────────────┐
│ hoopal.py — CLI entry point, wires the 4 pipeline stages     │
│                                                               │
│  ingest.frame_extractor.extract_frames()                     │
│      ↓ (frame_index, timestamp, frame)                        │
│  detect.basket_detector.BasketDetector.detect()               │
│      ↓ {ball, hoop, frame_shape}                               │
│  events.scoring_event.ScoringEventDetector.update()            │
│      ↓ ScoringEvent | None                                      │
│  clips.clip_exporter.export_clips()  (shells `ffmpeg`)          │
│      ↓ List[str] mp4 paths                                      │
└────────────────────────────────────────────────────────────┘
```

## Service boundaries

- **backend/** — stateful: SQLite (`users`, `jobs`, `verification_tokens`) +
  filesystem (`UPLOAD_DIR`, `HIGHLIGHTS_DIR`). Owns auth, quota, and job
  bookkeeping. See [backend.md](backend.md), [data.md](data.md).
- **ingest/ detect/ events/ clips/** — stateless CV libraries, no network or
  DB access. Contract between stages is an unvalidated dict (see root
  CLAUDE.md "Architecture"). Invoked both directly (`python hoopal.py ...`)
  and as a subprocess from `backend/jobs.py::_run_pipeline`.

## Note: CLAUDE.md is stale on this point

Root `CLAUDE.md` states "the pipeline has no entry script... running it
requires hand-written wiring code." That is no longer true: `hoopal.py`
(repo root, 91 lines) is a real `argparse` CLI entry point, and it is exactly
what `backend/jobs.py` subprocesses. Treat `hoopal.py` as the pipeline's
entry point going forward.

## External touchpoints

- **ffmpeg** (CLI) — `clips/clip_exporter.py` shells out per clip.
- **Resend** (HTTPS API) — `backend/routers/auth.py` sends verification
  email; `scripts/smoke_email.py` is an independent post-deploy check.
- **YOLOv8 weights** (`data/models/basketball.pt`, gitignored) — loaded via
  pickle in `detect/basket_detector.py`; not a network call but an untrusted
  local artifact (see CLAUDE.md pitfall #8).

Full detail: [backend.md](backend.md) · [data.md](data.md) · [dependencies.md](dependencies.md)
