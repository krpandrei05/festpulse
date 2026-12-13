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
    p.add_argument("--crowd-check", help="crowd_check.py output: images whose crowd was not drawn keep only people lying")
    p.add_argument("--crowd-min", type=float, default=3.0, help="texture inside boxes at or above which the crowd is drawn")
    args = p.parse_args()
    drawn = None
    if args.crowd_check:
        rows = [json.loads(l) for l in open(args.crowd_check, encoding="utf-8") if l.strip()]
        drawn = {(r["ep"], r["cam"], r["frame"]): r["in"] is not None and r["in"] >= args.crowd_min for r in rows}
    counts = build_yolo(SynthDataset(args.src), args.dst, args.splits, args.min_visible, args.link, drawn)
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    main()
