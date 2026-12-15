<!-- Generated: 2026-12-05 | Files scanned: 2 | Token estimate: ~380 -->

# Dependencies

Two disjoint requirement sets by design — a student running only the CV
pipeline shouldn't install a web framework, and API CI shouldn't pull
ultralytics/torch to run a 2s test suite.

## `requirements.txt` — pipeline (ingest/detect/events/clips, hoopal.py)

```
ultralytics>=8.0.0     YOLOv8 — custom-trained model, classes [basketball, hoop]
opencv-python>=4.8.0   frame extraction/decoding (ingest/frame_extractor.py)
numpy>=1.24.0
tqdm>=4.65.0
```

## `requirements-api.txt` — backend/ (FastAPI service)

```
fastapi>=0.115.0
uvicorn[standard]>=0.32.0
python-multipart>=0.0.18   required at import time for UploadFile
pydantic[email]>=2.9.0     EmailStr validation
PyJWT>=2.9.0                backend/security.py token create/decode
argon2-cffi>=23.1.0         backend/security.py password hashing
httpx>=0.27.0                Resend HTTP calls (auth.py, scripts/smoke_email.py)
```

## External services (network)

| Service | Used by | Notes |
|---|---|---|
| **Resend** (api.resend.com) | `backend/routers/auth.py::_send_verification_email`, `scripts/smoke_email.py` | gated by `HOOPAI_RESEND_API_KEY`; `EMAIL_ENABLED` flag; disabled → signups let through unverified unless `HOOPAI_REQUIRE_EMAIL=1` |

## External services (local, not network)

| Tool | Used by | Notes |
|---|---|---|
| **ffmpeg** (CLI) | `clips/clip_exporter.py` | `shutil.which` check before use; not pip-installable — `brew install ffmpeg` |
| **SQLite** (stdlib `sqlite3`) | `backend/database.py` | WAL mode; file on disk, see data.md |

## Local untracked artifact

`data/models/basketball.pt` — custom YOLOv8 weights, **not in the repo**
(gitignored). Loaded via `torch.load`-based pickle in
`detect/basket_detector.py::BasketDetector.__init__`; treat as executable
code if its provenance is untrusted (root CLAUDE.md pitfall #8).

## Dev-only

`pytest` — not pinned in either requirements file; install separately to run
`tests/` (covers `backend/` only; the pipeline has no tests).
