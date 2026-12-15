"""
scripts/build_dataset.py
Merge Roboflow YOLO exports into one training set with HoopAI's class order.

    python scripts/build_dataset.py \
        --public  ~/Downloads/public_export \
        --own     ~/Downloads/own_export \
        --val-videos IMG_2624 \
        --out     ~/HoopAI-data/datasets/hoopai_v1

Class names are matched case-insensitively against the target order
basketball = 0, hoop = 1 (see detect/basket_detector.py ModelClass), so an
export whose own numbering differs - or that carries a stray class such as a
misspelt duplicate - is remapped rather than trusted. A class with no target
is dropped, and reported if it actually had boxes.

Public exports keep their own train/valid/test split. Own footage is split by
source video instead (--val-videos / --test-videos): frames from one game are
near-identical, so letting a random split scatter them across train and valid
makes the validation score look better than the model is.

The output goes outside the repo by default; it contains game footage.
"""

import argparse
import ast
import re
import shutil
from collections import Counter
from pathlib import Path

TARGET = ["basketball", "hoop"]
SPLITS = ("train", "valid", "test")
# Known misspellings in our own Roboflow project's class list.
ALIASES = {"baskeball": "basketball"}


def _read_names(data_yaml: Path) -> list:
    # Roboflow writes `names: ['a', 'b']` on one line. Parsed by hand because
    # ultralytics no longer pulls in PyYAML, and this is the only key needed.
    for line in data_yaml.read_text().splitlines():
        if line.startswith("names:"):
            return list(ast.literal_eval(line.split(":", 1)[1].strip()))
    raise ValueError(f"{data_yaml}: no single-line `names: [...]` entry")


def _class_map(export: Path) -> dict:
    names = _read_names(export / "data.yaml")
    mapping = {}
    for i, name in enumerate(names):
        key = name.strip().lower()
        key = ALIASES.get(key, key)
        if key in TARGET:
            mapping[i] = TARGET.index(key)
    print(f"  {export.name}: names {names} -> {mapping}")
    return mapping


def _video_of(image: Path) -> str:
    # Roboflow names frames "<video>_<ext>-<frame>_jpg.rf.<hash>.jpg";
    # "IMG_2362-2" is the same recording as "IMG_2362" (a duplicated file).
    m = re.match(r"(IMG_\d+)", image.name)
    return m.group(1) if m else image.name.split("_")[0]


def _copy(image: Path, label_dir: Path, mapping: dict, out: Path, split: str,
          prefix: str, stats: Counter, dropped: Counter) -> None:
    label = label_dir / (image.stem + ".txt")
    lines = []
    if label.exists():
        for line in label.read_text().splitlines():
            parts = line.split()
            if not parts:
                continue
            cls = int(parts[0])
            if cls not in mapping:
                dropped[cls] += 1
                continue
            lines.append(" ".join([str(mapping[cls])] + parts[1:]))
            stats[(split, TARGET[mapping[cls]])] += 1
    name = f"{prefix}_{image.name}"
    shutil.copy2(image, out / split / "images" / name)
    (out / split / "labels" / (Path(name).stem + ".txt")).write_text(
        "\n".join(lines) + ("\n" if lines else ""))
    stats[(split, "images")] += 1


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[2])
    p.add_argument("--public", type=Path, action="append", default=[],
                   help="Export whose own split is kept (repeatable)")
    p.add_argument("--own", type=Path, action="append", default=[],
                   help="Own-footage export, re-split by video (repeatable)")
    p.add_argument("--val-videos", nargs="*", default=[])
    p.add_argument("--test-videos", nargs="*", default=[])
    p.add_argument("--out", type=Path,
                   default=Path.home() / "HoopAI-data" / "datasets" / "hoopai")
    args = p.parse_args()

    out = args.out.expanduser()
    if out.exists():
        shutil.rmtree(out)
    for s in SPLITS:
        (out / s / "images").mkdir(parents=True)
        (out / s / "labels").mkdir(parents=True)

    stats, dropped = Counter(), Counter()
    for i, export in enumerate(args.public):
        export = export.expanduser()
        mapping = _class_map(export)
        for s in SPLITS:
            for img in sorted((export / s / "images").glob("*")):
                _copy(img, export / s / "labels", mapping, out, s, f"pub{i}", stats, dropped)

    videos = Counter()
    for i, export in enumerate(args.own):
        export = export.expanduser()
        mapping = _class_map(export)
        for s in SPLITS:
            for img in sorted((export / s / "images").glob("*")):
                video = _video_of(img)
                split = ("valid" if video in args.val_videos
                         else "test" if video in args.test_videos else "train")
                videos[(video, split)] += 1
                _copy(img, export / s / "labels", mapping, out, split, f"own{i}", stats, dropped)

    # Absolute `path:` is safe here: this file lives with the data, outside
    # the repo, and an absolute root is the only form every ultralytics
    # version resolves the same way (CLAUDE.md pitfall 5).
    (out / "data.yaml").write_text(
        f"path: {out}\ntrain: train/images\nval: valid/images\n"
        f"test: test/images\nnc: {len(TARGET)}\nnames: {TARGET}\n")

    print("\n  Own footage by video:")
    for (video, split), n in sorted(videos.items()):
        print(f"    {video:<12} {split:<6} {n} frames")
    print("\n  Result:")
    for s in SPLITS:
        print(f"    {s:<6} {stats[(s, 'images')]:>5} images  "
              f"{stats[(s, 'basketball')]:>5} ball  {stats[(s, 'hoop')]:>5} hoop")
    if dropped:
        print(f"\n  Dropped boxes of unmapped classes: {dict(dropped)}")
    print(f"\n  data.yaml -> {out / 'data.yaml'}")


if __name__ == "__main__":
    main()
