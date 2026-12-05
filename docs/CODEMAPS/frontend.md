<!-- Generated: 2026-12-05 | Files scanned: 0 | Token estimate: ~60 -->

# Frontend

**There is no frontend in this repository.** No `src/`, `static/`,
`templates/`, or SPA scaffold exists anywhere in the tree (confirmed by
directory search — only `backend/`, `ingest/`, `detect/`, `events/`,
`clips/`, `tests/`, `scripts/`, and docs).

`backend/` is a pure JSON API (FastAPI) meant to be consumed by a client
hosted elsewhere. `backend/config.py::CORS_ORIGINS` / `CORS_ORIGIN_REGEX`
default to `http://localhost:5173,http://localhost:3000` (Vite/CRA dev
ports), which is the only hint of an expected frontend origin — no such
client is checked into this repo.

If a frontend is added later, regenerate this file and point it at
[backend.md](backend.md) for the routes it will call.
