"""scripts/local_dev.py
Local dev convenience: checks the environment, then starts backend and/or frontend.

This is a thin convenience wrapper around commands you can always run by hand —
`--check` prints those commands, so this script is never the only way to know
how to start things. See CLAUDE.md for why `hoopal.py` (not this file) is the
pipeline's one real entry point.

    python scripts/local_dev.py                 # start backend + frontend
    python scripts/local_dev.py --check         # readiness only, starts nothing
    python scripts/local_dev.py --backend-only   # uvicorn only
    python scripts/local_dev.py --frontend-only  # vite only
    python scripts/local_dev.py --test           # python -m pytest, starts nothing

Ctrl+C stops whatever this started.
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = REPO_ROOT / "frontend"
ENV_FILE = REPO_ROOT / ".env"

# Kept in sync with backend/config.py's MIN_SECRET_LENGTH by hand; that module
# cannot be imported here without HOOPAI_SECRET_KEY already being set, which is
# exactly the thing this check runs before it exists.
MIN_SECRET_LENGTH = 32

BACKEND_CMD = ["uvicorn", "backend.main:app", "--reload", "--port", "8000"]
FRONTEND_CMD = ["npm", "run", "dev"]


def _secret_key() -> str:
    """The trimmed value of HOOPAI_SECRET_KEY in .env, or "" if unset/missing."""
    if not ENV_FILE.exists():
        return ""
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line.startswith("HOOPAI_SECRET_KEY="):
            return line.split("=", 1)[1].strip()
    return ""


def check_backend() -> list[str]:
    """Problems that would stop `uvicorn backend.main:app` from booting."""
    problems = []
    if not shutil.which("uvicorn"):
        problems.append("uvicorn not found — pip install -r requirements-api.txt")
    if not ENV_FILE.exists():
        problems.append(".env missing — cp .env.example .env, then fill in HOOPAI_SECRET_KEY")
    elif len(_secret_key()) < MIN_SECRET_LENGTH:
        problems.append(
            "HOOPAI_SECRET_KEY missing or shorter than 32 chars in .env — generate one with: "
            "python -c 'import secrets; print(secrets.token_urlsafe(48))'"
        )
    return problems


def check_frontend() -> list[str]:
    """Problems that would stop `npm run dev` from booting."""
    problems = []
    if not shutil.which("npm"):
        problems.append("npm not found — install Node.js")
    elif not (FRONTEND_DIR / "node_modules").exists():
        problems.append("frontend/node_modules missing — run: cd frontend && npm install")
    return problems


def backend_warnings() -> list[str]:
    """Non-blocking notes: the API boots fine without these, but job processing will fail.

    See CLAUDE.md pitfall 8 (model weights are gitignored, not in the repo) and
    pitfall about FFmpeg being invoked directly by clips/clip_exporter.py.
    """
    warnings = []
    if not shutil.which("ffmpeg"):
        warnings.append("ffmpeg not found — brew install ffmpeg (needed to export clips)")
    if not (REPO_ROOT / "data" / "models" / "basketball.pt").exists():
        warnings.append("data/models/basketball.pt missing — jobs will fail at detection")
    return warnings


def print_checks() -> bool:
    """Prints readiness for backend and frontend. Returns True if both are ready."""
    ok = True
    for label, problems in (("Backend ", check_backend()), ("Frontend", check_frontend())):
        if problems:
            ok = False
            print(f"  {label} : not ready")
            for problem in problems:
                print(f"    - {problem}")
        else:
            print(f"  {label} : ready")
    for warning in backend_warnings():
        print(f"  Note     : {warning}")
    print()
    print("  Manual commands, if you'd rather not use this script:")
    print("    uvicorn backend.main:app --reload --port 8000 --env-file .env")
    print("    (cd frontend && npm install && npm run dev)")
    return ok


def run_tests() -> int:
    if importlib.util.find_spec("pytest") is None:
        print("  pytest not installed — pip install pytest, then re-run with --test")
        return 1
    print("  Running: python -m pytest")
    return subprocess.run([sys.executable, "-m", "pytest"], cwd=REPO_ROOT).returncode


def serve(start_backend: bool, start_frontend: bool) -> int:
    processes: list[subprocess.Popen] = []
    try:
        if start_backend:
            print("  Backend  : http://localhost:8000")
            args = BACKEND_CMD + (["--env-file", str(ENV_FILE)] if ENV_FILE.exists() else [])
            processes.append(subprocess.Popen(args, cwd=REPO_ROOT))
        if start_frontend:
            print("  Frontend : http://localhost:5173")
            # npm ships as npm.cmd on Windows, which CreateProcess cannot exec
            # directly without a shell; POSIX needs no shell for this fixed,
            # argument-free command.
            processes.append(
                subprocess.Popen(FRONTEND_CMD, cwd=FRONTEND_DIR, shell=(sys.platform == "win32"))
            )
        while True:
            for proc in processes:
                if proc.poll() is not None:
                    return proc.returncode
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n  Stopping...")
        return 0
    finally:
        for proc in processes:
            if proc.poll() is None:
                proc.terminate()
        for proc in processes:
            proc.wait()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="print readiness and manual commands; start nothing")
    group.add_argument("--backend-only", action="store_true", help="start only the backend (uvicorn)")
    group.add_argument("--frontend-only", action="store_true", help="start only the frontend (vite)")
    group.add_argument("--test", action="store_true", help="run python -m pytest instead of serving")
    args = parser.parse_args()

    if args.check:
        return 0 if print_checks() else 1
    if args.test:
        return run_tests()

    start_backend = not args.frontend_only
    start_frontend = not args.backend_only
    problems = (check_backend() if start_backend else []) + (check_frontend() if start_frontend else [])
    if problems:
        print("  Not ready:")
        for problem in problems:
            print(f"    - {problem}")
        return 1
    return serve(start_backend, start_frontend)


if __name__ == "__main__":
    sys.exit(main())
