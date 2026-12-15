"""
clips/clip_exporter.py
Uses FFmpeg to cut highlight clips around each scoring event.
Each clip = [event_time - pre_roll] to [event_time + post_roll].
"""

import subprocess
import shutil
from pathlib import Path
from typing import List
from events.scoring_event import ScoringEvent


def _check_ffmpeg():
    if not shutil.which("ffmpeg"):
        raise OSError(
            "ffmpeg not found. Install it with:  brew install ffmpeg"
        )


def _fingerprint(out_file: Path):
    """(mtime_ns, size) of an existing file, or None when it is absent."""
    try:
        st = out_file.stat()
    except OSError:
        # Silent by design, unlike _remove_partial's except block below: this
        # fires on every clip whose output file doesn't exist yet — the
        # overwhelmingly common case here, not a failure — so logging it would
        # spam the console on every normal export. _remove_partial's unlink()
        # only runs after this same check just confirmed the file exists, so
        # an OSError there is a genuine, rare failure worth naming.
        #
        # Deliberately as broad as `_remove_partial`'s own OSError handling,
        # not narrowed to FileNotFoundError: both of this function's callers
        # are in export_clips' per-clip loop, which must not let one clip's
        # filesystem hiccup (PermissionError, a stale network-mount handle,
        # ...) abort the whole batch. A real problem at this path still gets
        # surfaced with full context — the ffmpeg call that follows reports
        # its own failure independently (returncode + stderr, see below).
        return None
    return (st.st_mtime_ns, st.st_size)


def _remove_partial(out_file: Path, before) -> None:
    """Drop the truncated file a killed or failed ffmpeg leaves behind.

    Failed clips are absent from the returned list, so without this the output
    directory still holds an unplayable mp4 that looks like a real highlight.

    Only removes what THIS invocation wrote: ffmpeg can fail before it ever
    opens the output (unparseable argument, unreadable input), and in that case
    a clip left by an earlier successful run is still intact — deleting it would
    destroy good output over an unrelated failure. `before` is the fingerprint
    taken just before the ffmpeg call; an unchanged file is left alone.
    """
    after = _fingerprint(out_file)
    if after is None or (before is not None and after == before):
        return

    try:
        out_file.unlink(missing_ok=True)
    except OSError as exc:
        # Cleanup is best-effort; losing it must not abort the remaining clips.
        # Still named and printed, like every other failure path in this
        # function — silently leaving a corrupt partial mp4 behind is exactly
        # the failure mode this function exists to prevent.
        print(f"  ⚠️  Could not remove partial clip {out_file.name}: {exc}")


def export_clips(
    video_path: str,
    events: List[ScoringEvent],
    output_dir: str,
    pre_roll: float = 4.0,   # seconds before the basket
    post_roll: float = 2.0,  # seconds after the basket
    timeout: float = 120.0,  # per-clip wall-clock budget for one ffmpeg call
) -> List[str]:
    """
    Export one highlight clip per scoring event.

    Returns the list of successfully written file paths.

    A single FFmpeg failure is reported and skipped rather than aborting the
    batch, so the returned list may be SHORTER than `events`. Callers that need
    to know compare `len(result)` against `len(events)`; every skipped event is
    named in the printed summary. A clip that exceeds `timeout` counts as such a
    failure: raise it for unusually long pre/post rolls or very slow storage.
    """
    _check_ffmpeg()

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    video_name = Path(video_path).stem
    output_paths = []
    failed = []

    for i, event in enumerate(events, start=1):
        start = max(0.0, event.timestamp_seconds - pre_roll)
        # Derived from the clamped start, not from pre_roll + post_roll: for a
        # basket inside the first `pre_roll` seconds the start clamps to 0, and a
        # constant duration would push the cut that much further past the basket
        # than the documented window above.
        duration = event.timestamp_seconds + post_roll - start

        out_file = out_dir / f"{video_name}_basket_{i:03d}_t{event.timestamp_seconds:.1f}s.mp4"

        cmd = [
            "ffmpeg",
            "-y",                        # overwrite without asking
            "-ss", str(start),
            "-i", video_path,
            "-t", str(duration),
            "-c:v", "libx264",
            "-crf", "23",
            "-preset", "fast",
            "-c:a", "aac",
            str(out_file),
        ]

        print(f"  Exporting clip {i}/{len(events)}: {out_file.name}")
        # Taken before the call so cleanup can tell "ffmpeg truncated this" from
        # "an earlier run left a finished clip here and ffmpeg never touched it".
        before = _fingerprint(out_file)
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout
            )
        except subprocess.TimeoutExpired:
            # Unbounded, a wedged ffmpeg (odd container, stalled network mount,
            # hung decoder) blocks this sequential loop forever and prints
            # nothing further, so the whole batch hangs with no diagnosis.
            failed.append(event)
            _remove_partial(out_file, before)
            print(
                f"  ⚠️  FFmpeg timed out after {timeout:.0f}s on clip "
                f"{i}/{len(events)} (event @ {event.timestamp_seconds:.1f}s, "
                f"frame {event.frame_index})"
            )
            continue

        if result.returncode != 0:
            # Name the event, not just the loop index: the index alone does not
            # say which basket was lost once the caller only has the returned list.
            failed.append(event)
            _remove_partial(out_file, before)
            print(
                f"  ⚠️  FFmpeg failed on clip {i}/{len(events)} "
                f"(event @ {event.timestamp_seconds:.1f}s, frame {event.frame_index}, "
                f"exit {result.returncode}):\n{result.stderr}"
            )
        else:
            output_paths.append(str(out_file))

    if failed:
        # Without this the caller sees a short list and cannot tell a failed
        # export apart from "fewer events were detected".
        missed = ", ".join(f"{e.timestamp_seconds:.1f}s" for e in failed)
        print(
            f"  {len(output_paths)}/{len(events)} clips exported, "
            f"{len(failed)} failed at: {missed}"
        )

    return output_paths
