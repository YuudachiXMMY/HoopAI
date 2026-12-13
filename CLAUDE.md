# CLAUDE.md

Basketball scoring detection and highlight-clip pipeline. Pure Python, offline batch processing, not a service.

## The single most important thing

**`hoopal.py` at the repo root is the pipeline's entry point.** `ingest/`, `detect/`, `events/` and
`clips/` are themselves still libraries with no CLI of their own — no `if __name__ == "__main__"`
inside any of them — but `hoopal.py` already wires the four stages into a runnable `argparse` CLI
(`python hoopal.py --input <video> --output <dir>`), so do not write that wiring by hand. It is also
exactly what `backend/jobs.py::_run_pipeline` subprocesses to run a job, so it is the pipeline's one
real entry point either way you reach it. See [README · Local pipeline CLI](README.md#local-pipeline-cli).

Three more things in the tree are not part of that and do run directly: `backend/` is a FastAPI service
(`uvicorn backend.main:app`, deployed — see [STUDENT_GUIDE · Part 2](docs/STUDENT_GUIDE.md));
`scripts/smoke_email.py` is a post-deploy check; and `frontend/` is a separate Vite + React + TypeScript
app with its own `package.json` (`npm run dev` / `npm run build`). **Most of the rest of this file
describes the pipeline only and predates `backend/` and `frontend/`; treat its claims as unverified for
anything under either.**

## Code search

`.codegraph/` is already indexed → use `codegraph_explore` before grep when locating or understanding code.

## Architecture

Four pipeline stages, one-way data flow:

```
ingest.frame_extractor.extract_frames(video, sample_every_n)
    → yield (frame_index, timestamp_seconds, frame)
detect.basket_detector.BasketDetector.detect(frame)
    → {"ball": det|None, "balls": [det, ...], "hoop": det|None, "hoops": [det, ...], "frame_shape": (h, w)}
events.scoring_event.ScoringEventDetector.update(frame_index, timestamp, detection)
    → ScoringEvent | None   (on a hit it is also appended to .events)
clips.clip_exporter.export_clips(video, events, output_dir, pre_roll, post_roll, timeout)
    → List[str] (mp4 paths, possibly shorter than events — failed clips are skipped)
```

The contract between stages is a bare dict with no schema validation. The shape of `det` is fixed as
`{"box": [x1,y1,x2,y2], "confidence": float, "center": (cx, cy)}` — changing either end requires
changing the other.

Model: custom-trained YOLOv8, two classes `['basketball', 'hoop']`, weights at
`data/models/basketball.pt` (gitignored, not in the repository).

## Commands

No `Makefile` / `pyproject.toml` / `package.json`, and no wrapper scripts.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
brew install ffmpeg                    # clips/ invokes ffmpeg on the command line

# Run the pipeline end to end (see "The single most important thing" above)
python hoopal.py --input <video> --output <output_dir>

# Resume training. You must pass data= explicitly: the checkpoint stores the training machine's
# absolute path, which does not exist locally and gets discarded.
yolo detect train resume=True \
  model=runs/detect/data/models/basketball/weights/last.pt \
  data="$PWD/data/basketball_dataset/hoopai.yaml"

# Detection only, with annotated visual output and no scoring logic
yolo detect predict model=data/models/basketball.pt source=<video> conf=0.35

# Dataset prep utilities (sample frames for labeling, merge labeled batches)
python scripts/extract_frames.py --help
python scripts/build_dataset.py --help
```

## Pitfalls

1. **Hardcoded class indices** — `ModelClass` in `detect/basket_detector.py` (`BALL = 0` / `HOOP = 1`,
   with `BALL_CLASS` / `HOOP_CLASS` as aliases). The model's actual class names are **not** verified
   after loading, so if you swap in a model with a different class order, ball and hoop are silently
   swapped and the pipeline outputs zero events without erroring.

2. **`sample_every_n` is coupled to `min_downward_frames`** — the downward check counts **sampled
   frames**, not video frames. When you raise `sample_every_n` for speed you must lower
   `min_downward_frames` accordingly, otherwise the required run of descending frames is never reached
   and everything is missed.

3. **A basket means the ball goes *through* the rim, and the thresholds are hardcoded** — the ball must
   be seen above a hoop (`_above_rim`, `margin=1.4` sideways) and later be inside that hoop's width and
   past `_THROUGH_FRACTION` (0.4) of its box height (`_below_rim`), while moving down. Both live in
   `events/scoring_event.py`, not on `ScoringEventDetector`, so tuning them requires a source change.
   A rim-out that falls just outside the rim can still pass in a side-on 2D view (IMG_5369 at 17.8 s).

4. **Scoring requires ball and hoop visible in the same frame** — `ScoringEventDetector.update` returns
   immediately if there is no ball or no hoop. No events are produced for any stretch where the hoop is
   occluded or out of frame. When several hoops are in view (`"hoops"`, most confident first; `"hoop"` is
   just `hoops[0]`), the ball counts if it goes through **any** of them — the game hoop is often not the most
   confident one. That also means a ball dropping past a side hoop in the picture can score; picking out
   the game hoops is the open part of issue 15. Balls work the same way (`"balls"`): scoring follows each
   ball separately (`_Track`), joining detections only if they are within `_MAX_STEP` (0.75) hoop widths
   per video frame, and forgets a ball unseen for `_TRACK_LOST_FRAMES` (15). Without that, a second ball
   on the floor or a bit of rim mistaken for a ball gets stitched onto the real shot's path.

5. **`data=` must be an absolute path when training** — all four YAML files write `train: train/images`
   and set no `path:`, so the dataset root is taken from the parent directory of the `data=` argument.
   And since `check_file` returns the string you passed verbatim, a relative `data=` makes the root
   relative too, which ultralytics ≤ 8.3.133 then rewrites **unconditionally** under its own
   `datasets_dir` setting (the `path.exists()` guard was only added in ≥ 8.3.134).
   `requirements.txt` allows `>=8.0.0`, so only `data="$PWD/..."` holds across the entire range — this
   was measured on 8.4.177 and 8.3.133 against real data; the result table and source references are in
   the [RUNBOOK](docs/RUNBOOK.md#dataset-yaml-paths). **Do not commit machine-local absolute paths into
   the YAML files.** (Note: omitting `path:` and writing a relative `path:` go through the same line of
   code, with no asymmetry — an earlier claim to the contrary in this file has been corrected.)

6. **The model is undertrained** — only 2 of 20 epochs completed, mAP50 ≈ 0.76. When investigating
   missed baskets, suspect this before the scoring logic.

7. **Sample video filenames contain spaces** — e.g. `data/samples/IMG_2362 2.MOV`, which must be quoted
   in the shell.

8. **Loading `.pt` weights executes code** — `YOLO(path)` goes through pickle-based `torch.load`. The
   weights are not in the repository and carry no signature, so treat any file you place in
   `data/models/` the same as a script you are willing to run directly. When the source is not under
   your control, pass a checksum to `BasketDetector(expected_sha256=...)` (a TOCTOU window between
   verification and loading remains and cannot be eliminated).

9. **`project=` must be absolute too** — a relative `project` resolves differently by version: 8.3.133
   resolves it against cwd to `data/models/<name>`, while 8.4.177 nests it under `runs_dir/<task>/` as
   `runs/detect/data/models/<name>` (both measured). An absolute path is consistent across versions.
   Also, `runs/detect/data/models/basketball/weights/` holds leftovers from that historical 2-epoch
   training run, so `cp`-ing from it silently deploys old weights — see
   [RUNBOOK](docs/RUNBOOK.md#weight-output-path-use-an-absolute-project).

## Code style

No linter / formatter / pre-commit hook. The existing conventions:

- First line of a module docstring is the module path, the next line its responsibility
- Public functions carry type annotations; those returning a `dict` describe its structure in the docstring
- Private helpers use a single leading underscore (`_below_rim`, `_check_ffmpeg`)
- Paths use `pathlib.Path`
- Status output uses `print`, indented by two spaces (`  Video : ...`) — no `logging`
- Structured data uses `@dataclass`

## Testing

`tests/` covers both `backend/` and the pipeline — run it with `python -m pytest` from the repo root.
`pytest` is not in either requirements file, so install it separately. The suite is currently green
(129 passed); a prior red baseline from commit `e3399c7` (login returning 403 for unverified accounts
without updating the tests) was fixed by `fix(auth): mark local accounts verified when outbound email
is disabled`.

`events/scoring_event.py` (`ScoringEventDetector` and its rim helpers) is covered by
`tests/test_scoring_event.py`, and `hoopal.py`'s `main()` end to end by `tests/test_pipeline_cli.py`.
`ingest/frame_extractor.py`, `detect/basket_detector.py` and `clips/clip_exporter.py` still have no
dedicated tests — the latter two need `cv2.VideoCapture`/`YOLO`/`subprocess.run` mocked to avoid
depending on real weights, video and FFmpeg.

## Documentation sync

README / CONTRIBUTING / RUNBOOK contain 4 `<!-- AUTO-GENERATED -->` blocks, each with its own source of truth:

| Block location | Source of truth |
|----------------|-----------------|
| README "Python dependencies" | `requirements.txt` |
| README "Module reference" | the modules' exported symbols and signatures |
| CONTRIBUTING "Command reference" | `requirements.txt` + `runs/detect/data/models/basketball/args.yaml` |
| RUNBOOK "Current model status" | `runs/.../args.yaml` + `runs/.../results.csv` |

When changing a source of truth, regenerate the corresponding block; do not hand-edit the block contents.

## Git

- Commit messages use Conventional Commits (`feat:` / `fix:` / `docs:` / `refactor:` / `test:` / `chore:`)
- Never commit: model weights (`*.pt`), videos (`*.mp4` / `*.MOV`), dataset images, `runs/`, machine-local absolute paths
