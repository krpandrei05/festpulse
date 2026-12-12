"""G0 baseline: a pretrained detector on VisDrone-DET, person only, day and night.

Usage (on Kaggle, after unzipping VisDrone2019-DET-val):
    python scripts/g0_visdrone.py --root /kaggle/working/VisDrone2019-DET-val --imgsz 640 1280

Prints one JSON line per (imgsz, lighting) and writes them all to --out.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from ultralytics import YOLO
from ultralytics.utils.torch_utils import get_flops

from festpulse_ml.eval.lighting import DEFAULT_MAX_MEAN_LUMA, is_night
from festpulse_ml.eval.metrics import ImageResult, detection_metrics
from festpulse_ml.eval.visdrone import parse_visdrone

COCO_PERSON = 0


def evaluate(model: YOLO, root: Path, imgsz: int, max_mean_luma: float) -> list[dict]:
    images = sorted((root / "images").glob("*.jpg"))
    by_light: dict[str, list[ImageResult]] = {"all": [], "day": [], "night": []}
    inference_ms: list[float] = []
    for path in images:
        people, ignored = parse_visdrone((root / "annotations" / f"{path.stem}.txt").read_text())
        r = model.predict(str(path), imgsz=imgsz, conf=0.001, classes=[COCO_PERSON],
                          max_det=1000, verbose=False)[0]
        preds = [(tuple(map(float, b)), float(c))
                 for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
        result = ImageResult(preds=preds, people=people, ignored=ignored)
        light = "night" if is_night(r.orig_img, max_mean_luma) else "day"
        by_light["all"].append(result)
        by_light[light].append(result)
        inference_ms.append(r.speed["inference"])

    params = sum(p.numel() for p in model.model.parameters())
    gflops = get_flops(model.model, imgsz)
    rows = []
    for light, results in by_light.items():
        m = detection_metrics(results)
        rows.append({
            "dataset": root.name, "model": Path(str(model.ckpt_path)).name, "imgsz": imgsz,
            "lighting": light, "images": len(results), "people": m.n_people,
            "recall@0.25": round(m.recall, 3), "precision@0.25": round(m.precision, 3),
            "ap50": round(m.ap50, 3),
            "params_m": round(params / 1e6, 2), "gflops": round(gflops, 1),
            "inference_ms_median": round(statistics.median(inference_ms[1:] or inference_ms), 1),
            "night_max_mean_luma": max_mean_luma,
        })
    return rows


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--weights", default="yolo11n.pt")
    p.add_argument("--imgsz", type=int, nargs="+", default=[640, 1280])
    p.add_argument("--max-mean-luma", type=float, default=DEFAULT_MAX_MEAN_LUMA)
    p.add_argument("--out", type=Path, default=Path("g0_visdrone.jsonl"))
    args = p.parse_args()

    model = YOLO(args.weights)
    with args.out.open("w") as f:
        for imgsz in args.imgsz:
            for row in evaluate(model, args.root, imgsz, args.max_mean_luma):
                print(json.dumps(row))
                f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
