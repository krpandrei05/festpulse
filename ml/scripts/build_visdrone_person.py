"""Build a one-class (person) YOLO dataset from VisDrone-DET splits.

Person = VisDrone pedestrian + people. Ignored regions are filled grey, so unlabelled
people are not learned as background.

Usage:
    python scripts/build_visdrone_person.py --split train=/data/VisDrone2019-DET-train \
        --split val=/data/VisDrone2019-DET-val --dst /kaggle/working/visdrone-person
Writes <dst>/images/<split>/, <dst>/labels/<split>/ and <dst>/data.yaml.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import cv2

from festpulse_ml.data.masking import mask_regions
from festpulse_ml.data.yolo_format import to_yolo_lines
from festpulse_ml.eval.visdrone import parse_visdrone


def build_split(src: Path, dst: Path, split: str) -> tuple[int, int]:
    img_dir, lbl_dir = dst / "images" / split, dst / "labels" / split
    img_dir.mkdir(parents=True, exist_ok=True)
    lbl_dir.mkdir(parents=True, exist_ok=True)
    n_images = n_people = 0
    for path in sorted((src / "images").glob("*.jpg")):
        people, ignored = parse_visdrone((src / "annotations" / f"{path.stem}.txt").read_text())
        image = cv2.imread(str(path))
        h, w = image.shape[:2]
        if ignored:
            cv2.imwrite(str(img_dir / path.name), mask_regions(image, ignored), [cv2.IMWRITE_JPEG_QUALITY, 95])
        else:
            shutil.copy(path, img_dir / path.name)
        lines = to_yolo_lines(people, w, h)
        (lbl_dir / f"{path.stem}.txt").write_text("\n".join(lines) + ("\n" if lines else ""))
        n_images += 1
        n_people += len(lines)
    return n_images, n_people


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--split", action="append", required=True, help="name=path, e.g. train=/data/VisDrone2019-DET-train")
    p.add_argument("--dst", type=Path, required=True)
    args = p.parse_args()

    splits = dict(s.split("=", 1) for s in args.split)
    for name, src in splits.items():
        n_images, n_people = build_split(Path(src), args.dst, name)
        print(f"{name}: {n_images} images, {n_people} people")
    yaml = [f"path: {args.dst.resolve()}"] + [f"{name}: images/{name}" for name in splits] + ["names:", "  0: person"]
    (args.dst / "data.yaml").write_text("\n".join(yaml) + "\n")


if __name__ == "__main__":
    main()
