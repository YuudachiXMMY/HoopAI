"""
scripts/extract_frames.py
Pull still frames out of game videos for labeling.

    python scripts/extract_frames.py ~/Downloads/IMG_5296.mov --fps 2
    python scripts/extract_frames.py ~/Videos/*.MOV --fps 8 --out ~/HoopAI-data/frames

Each video gets its own folder, and every frame name carries the video name and
its timestamp (IMG_5296_t0004.50.jpg). Keeping the source video in the name is
what lets a train/valid split put a whole game on one side: near-identical
frames from one game in both sets inflate the validation score.

iPhone HDR (HLG / PQ) is converted to normal SDR colours first. Extracted as-is,
those frames come out grey and washed out, which hurts both labeling and the
model. Homebrew's ffmpeg has no tone-mapping filter, so on macOS the conversion
goes through the system's own `avconvert`.

Frames default to ~/HoopAI-data, outside the repository, so footage of players
(often minors) cannot be committed by accident.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_OUT = Path.home() / "HoopAI-data" / "frames"
HDR_TRANSFERS = {"arib-std-b67", "smpte2084"}  # HLG, PQ


def _require(tool: str) -> None:
    if not shutil.which(tool):
        sys.exit(f"  {tool} not found. Install it with:  brew install ffmpeg")


def _error_detail(exc: subprocess.CalledProcessError) -> str:
    """The failing command's stderr, falling back to str(exc) when none was captured."""
    stderr = (exc.stderr or "").strip()
    return stderr if stderr else str(exc)


def _color_transfer(video: Path) -> str:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=color_transfer", "-of", "json", str(video)],
        capture_output=True, text=True, check=True,
    )
    streams = json.loads(out.stdout).get("streams", [])
    return streams[0].get("color_transfer", "") if streams else ""


def _to_sdr(video: Path, tmp_dir: Path) -> Path:
    if not shutil.which("avconvert"):
        print(f"  Warning: {video.name} is HDR and avconvert (macOS) is unavailable; "
              "frames will look washed out.")
        return video
    sdr = tmp_dir / f"{video.stem}_sdr.mp4"
    subprocess.run(
        ["avconvert", "--source", str(video), "--preset", "Preset1920x1080",
         "--output", str(sdr), "--replace"],
        capture_output=True, text=True, check=True,
    )
    return sdr


def extract(video: Path, out_root: Path, fps: float) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        source = video
        if _color_transfer(video) in HDR_TRANSFERS:
            print(f"  {video.name}: HDR detected, converting to SDR first")
            source = _to_sdr(video, Path(tmp))

        pattern = Path(tmp) / "f_%06d.jpg"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(source),
             "-vf", f"fps={fps}", "-q:v", "2", str(pattern)],
            capture_output=True, text=True, check=True,
        )

        frames = sorted(Path(tmp).glob("f_*.jpg"))
        dest = out_root / video.stem
        dest.mkdir(parents=True, exist_ok=True)
        for i, frame in enumerate(frames):
            # fps filter emits frame i at time i/fps
            ts = i / fps
            frame.rename(dest / f"{video.stem}_t{ts:07.2f}.jpg")

    print(f"  {video.name}: {len(frames)} frames -> {dest}")
    return len(frames)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract frames from videos for labeling")
    parser.add_argument("videos", nargs="+", type=Path, help="Video file(s)")
    parser.add_argument("--fps", type=float, default=2.0,
                        help="Frames per second to keep (default 2; use 5-10 for shot clips)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help=f"Output root (default {DEFAULT_OUT})")
    args = parser.parse_args()

    _require("ffmpeg")
    _require("ffprobe")

    total = 0
    failed = []
    for video in args.videos:
        if not video.is_file():
            print(f"  Skipping {video}: not a file")
            continue
        try:
            total += extract(video.expanduser(), args.out.expanduser(), args.fps)
        except subprocess.CalledProcessError as exc:
            print(f"  {video.name}: failed ({_error_detail(exc)}), skipping")
            failed.append(video.name)

    print(f"\n  Total: {total} frames")
    if failed:
        print(f"  Failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
