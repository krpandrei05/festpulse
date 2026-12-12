"""Convert a simulator dataset (architecture §11) to a two-class YOLO dataset.

Usage (on Kaggle, after attaching the fp-synth-v{N} dataset):
    python ml/scripts/build_synth_yolo.py --src /kaggle/input/fp-synth-v1 --dst /tmp/fp-synth-yolo
Prints per split: images, boxes, person_down boxes.
"""

from __future__ import annotations

import argparse
import json

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.data.synth_yolo import build_yolo


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--src", required=True)
    p.add_argument("--dst", required=True)
    p.add_argument("--splits", nargs="*", help="default: every non-empty split in the manifest")
    p.add_argument("--min-visible", type=float, default=0.0)
    p.add_argument("--link", action="store_true", help="symlink images instead of copying")
    args = p.parse_args()
    counts = build_yolo(SynthDataset(args.src), args.dst, args.splits, args.min_visible, args.link)
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    main()
