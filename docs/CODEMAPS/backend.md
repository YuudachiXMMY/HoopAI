<!-- Generated: 2026-12-05 | Files scanned: 7 | Token estimate: ~550 -->

# Backend — `backend/` (FastAPI)

Deployed service. Run with `uvicorn backend.main:app`. No separate
service/repository layers — routers call `backend/database.py::connection()`
(raw SQL) and `backend/security.py` / `backend/jobs.py` directly.

## Middleware

`CORSMiddleware` (backend/main.py:78) — `allow_origins=config.CORS_ORIGINS`,
`allow_origin_regex=config.CORS_ORIGIN_REGEX`, `allow_credentials=False`
(deliberate — Bearer auth, not cookies), methods `GET,POST` only.

## Lifespan (backend/main.py:46)

`init_db()` → `jobs.fail_orphaned_jobs()` → `jobs.start_workers()` ... on
shutdown: `jobs.stop_workers()`.

## Routes

```
GET  /                                      → main.root
GET  /health                                → main.health → jobs.depth()

POST /auth/signup                           → auth.signup
                                                 → security.hash_password
                                                 → db: INSERT users, verification_tokens
                                                 → security.create_token
                                                 → auth._send_verification_email (Resend, async-of-response)
GET  /auth/verify/{token}                   → auth.verify_email → db: verification_tokens, users.verified=1
POST /auth/login                            → auth.login
                                                 → security.verify_password | waste_time_like_a_real_verify
                                                 → security.create_token

POST /video/upload                          → video.upload_video
                                                 → video._safe_suffix (extension allow-list)
                                                 → db: COUNT(jobs) WHERE user_id  (quota, config.MAX_JOBS_PER_USER)
                                                 → video._store_upload (streamed, config.MAX_UPLOAD_BYTES)
                                                 → db: INSERT jobs(status='pending')
                                                 → jobs.submit → Queue (QueueFull → 429)
GET  /video/results/{job_id}                → video.get_results
                                                 → video._load_owned_job (404 if not owned — no 403 oracle)
                                                 → video._queue_position
GET  /video/results/{job_id}/clips/{name}   → video.download_clip
                                                 → _load_owned_job + resolve()/is_relative_to() traversal guard
GET  /video/jobs                            → video.list_jobs
```

Auth dependency: `CurrentUser = Depends(current_user)` (video.py:69) decodes
the `Authorization: Bearer <jwt>` header via `security.decode_token`.

## Job execution — `backend/jobs.py`

In-process bounded `queue.Queue(maxsize=config.JOB_QUEUE_SIZE)` +
`config.JOB_WORKERS` daemon threads (default 1). Not durable — a restart
loses queued-but-unstarted jobs; `fail_orphaned_jobs()` marks anything left
`pending`/`processing` as `error` on next boot.

`_run_pipeline` → `subprocess.run([sys.executable, "hoopal.py", --input,
--output, --model, --sample], cwd=config.PIPELINE_ROOT,
timeout=config.JOB_TIMEOUT_SECONDS)`. Exit code drives status; stderr goes to
the log only (never returned to the client — see security.py comment on
`str(e)` leaking host paths).

## Key files

| File | Lines | Role |
|---|---|---|
| backend/config.py | 356 | env-driven settings, all tunables (`HOOPAI_*`) |
| backend/routers/video.py | 309 | upload/results/clip-download/list |
| backend/routers/auth.py | 231 | signup/verify/login |
| backend/jobs.py | 170 | queue + worker threads + subprocess |
| backend/database.py | 104 | sqlite3 connection + `init_db()` schema |
| backend/security.py | 124 | argon2id hashing, JWT create/decode |
| backend/main.py | 121 | app, lifespan, CORS, `/`, `/health` |

Schema detail: [data.md](data.md). Dependencies: [dependencies.md](dependencies.md).
