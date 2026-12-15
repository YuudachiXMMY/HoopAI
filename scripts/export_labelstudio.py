"""
scripts/export_labelstudio.py
Export a local Label Studio project's boxes as a YOLO dataset build_dataset.py can merge.

Run it with Label Studio's own Python, not the repo venv: it reads the
project straight from Label Studio's database through Django, which needs no
API token and works while the server is stopped or running.

    SENTRY_DSN= ~/.local/share/uv/tools/label-studio/bin/python \\
        scripts/export_labelstudio.py --project 1 \\
        --out ~/HoopAI-data/labeled/labelstudio_v2

Then merge it, holding whole games out for validation:

    python scripts/build_dataset.py --public <public export> \\
        --own ~/HoopAI-data/labeled/labelstudio_v2 --val-videos IMG_5296 IMG_5304

Only tasks with a submitted (not skipped) annotation are exported; when a task
has several, the most recently updated one wins. Images are copied out of the
local-files document root (--data-root), so the export stands on its own.
Frames with no boxes are kept as empty label files: they teach the model what
"nothing here" looks like.

SENTRY_DSN must be empty: Label Studio 1.23 ships a sentry-sdk it is not
compatible with, and crashes on start-up otherwise.
"""

import argparse
import glob
import os
import shutil
import sys
import urllib.parse
from collections import Counter
from pathlib import Path

TARGET = ["basketball", "hoop"]  # detect/basket_detector.py ModelClass order


def _setup_django() -> None:
    pkgs = glob.glob(str(Path(sys.prefix) / "lib" / "python*" / "site-packages" / "label_studio"))
    if not pkgs:
        sys.exit("  Label Studio not found in this interpreter. Run this script with "
                 "Label Studio's own Python (see the docstring).")
    sys.path.insert(0, pkgs[0])
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings.label_studio")
    import django
    django.setup()


def _image_path(task_data: dict, data_root: Path) -> Path:
    # Local-files URLs look like /data/local-files/?d=frames/IMG_5296/IMG_5296_t0000.00.jpg
    url = next(iter(task_data.values()))
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    if "d" not in query:
        raise ValueError(f"not a local-files URL: {url}")
    return data_root / urllib.parse.unquote(query["d"][0])


def _yolo_lines(result: list, stats: Counter) -> list:
    lines = []
    for region in result or []:
        if region.get("type") != "rectanglelabels":
            continue
        v = region["value"]
        name = v["rectanglelabels"][0].strip().lower()
        if name not in TARGET:
            stats[f"skipped {name}"] += 1
            continue
        # Label Studio stores the top-left corner and size as percentages.
        x, y, w, h = (min(max(v[k], 0.0), 100.0) / 100 for k in ("x", "y", "width", "height"))
        w, h = min(w, 1 - x), min(h, 1 - y)
        if w <= 0 or h <= 0:
            continue
        cls = TARGET.index(name)
        lines.append(f"{cls} {x + w / 2:.6f} {y + h / 2:.6f} {w:.6f} {h:.6f}")
        stats[name] += 1
    return lines


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[2])
    p.add_argument("--project", type=int, required=True, help="Label Studio project id")
    p.add_argument("--data-root", type=Path, default=Path.home() / "HoopAI-data",
                   help="LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT the server was started with")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()

    _setup_django()
    from tasks.models import Annotation

    out = args.out.expanduser()
    if out.exists():
        shutil.rmtree(out)
    (out / "train" / "images").mkdir(parents=True)
    (out / "train" / "labels").mkdir(parents=True)

    stats, done = Counter(), set()
    annotations = (Annotation.objects
                   .filter(project_id=args.project, was_cancelled=False)
                   .select_related("task").order_by("task_id", "-updated_at"))
    for ann in annotations:
        if ann.task_id in done:
            continue
        done.add(ann.task_id)
        src = _image_path(ann.task.data, args.data_root.expanduser())
        if not src.exists():
            stats["missing image"] += 1
            print(f"  missing: {src}")
            continue
        lines = _yolo_lines(ann.result, stats)
        shutil.copy2(src, out / "train" / "images" / src.name)
        (out / "train" / "labels" / f"{src.stem}.txt").write_text(
            "\n".join(lines) + ("\n" if lines else ""))
        stats["images"] += 1

    # build_dataset.py re-splits own footage by video, so one split is enough here.
    (out / "data.yaml").write_text(
        f"path: {out}\ntrain: train/images\nval: train/images\n"
        f"nc: {len(TARGET)}\nnames: {TARGET}\n")
    print(f"  Exported {stats['images']} images -> {out}")
    for key, n in sorted(stats.items()):
        if key != "images":
            print(f"    {key:<16}{n}")


if __name__ == "__main__":
    main()
