# HoopAI web

A React + Vite front end for the HoopAI API (`backend/`). Originally generated as a
Figma Make prototype, adapted here into real code and wired to the real backend
contract (`backend/routers/auth.py`, `backend/routers/video.py`).

## Run it locally

```bash
# 1. Start the backend (from the repo root, not this directory)
cd ..
python3 -m venv .venv && .venv/bin/pip install -r requirements-api.txt
HOOPAI_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')" \
  .venv/bin/python -m uvicorn backend.main:app --port 8000

# 2. Start the frontend (from this directory, in another terminal)
npm install
npm run dev
```

Open `http://localhost:5173`. In development, `src/api.ts` sends requests to
`/hoopai-api`, which `vite.config.ts` proxies to `http://localhost:8000` (override
with `HOOPAI_BACKEND_URL`). This avoids CORS entirely in dev — the browser only
ever talks to `localhost:5173`.

Processing an uploaded video requires `ultralytics`/`opencv-python` and the
(gitignored) model weights at `data/models/basketball.pt` — see the repo root
`requirements.txt` and `CLAUDE.md`. Without them, uploads still work end-to-end
(signup → login → upload → job created), but jobs finish with `status: "error"`
instead of `"done"`.

## Build

```bash
npm run build   # outputs to dist/
```

With no `VITE_API_BASE_URL` set, a production build points at
`https://hoopai.ithacateens.com`. Set `VITE_API_BASE_URL` to point a build at a
different backend — its origin must be on that backend's `HOOPAI_CORS_ORIGINS` /
`HOOPAI_CORS_ORIGIN_REGEX` allow-list (see the repo root `.env.example`).

## What's real and what isn't

Wired to the real backend: signup, email verification, login (including the
403-unverified / 429-locked-account / 401-invalid-credentials cases), logout,
video upload, the job list and per-job status/results polling, and clip
playback/download (fetched as an authenticated blob — `<video src>` and `<a
href>` can't carry the `Authorization` header this API requires).

The backend only stores an email and a password hash — no display name, bio,
photo, password-change, two-factor auth, linked accounts, leagues, billing, or
support chat. Those controls are visible (to match the original design) but
disabled with a "Coming soon" badge rather than faking success — see
`src/components/ComingSoon.tsx`.
