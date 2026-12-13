"""People lying down on simulator stills: does fp-person-det find them, and does the posture
rule call them down? With a confidence sweep, for the fixed cameras' lower threshold.

    ml/.venv/bin/python ml/scripts/still_falls.py ~/festpulse-recordings/fp-synth-v1 \
        --split ml/results/fp-synth-v1-split-stills.yaml --part tuning \
        --detections-cache ~/festpulse-recordings/det-cache --out still_falls.jsonl

Each camera image of each still goes through the detector once, at the live input size (1280
for kind "drone", 640 otherwise), at confidence 0.01 and up to 5000 boxes; the result is
cached. Each threshold is then applied to those boxes, with the live cap of `max_det` boxes
(the highest-confidence ones). This equals running the detector at that threshold: NMS keeps
a box or not whatever the boxes below the threshold.

Truth: labels on image lines only; a person lying is `posture == "down"`, counted when
visible_frac >= --min-visible. Each detection goes to the labelled person it overlaps most
(IoU >= --iou). Per camera kind and threshold:
- found: people lying with a detection;
- down: people lying with a detection the posture rule (PostureRule.is_down, the box-shape
  test; a still has no track, so no "seen upright before") calls down;
- false down / image: detections called down that are not on a person lying.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]

import run_pipeline as rp                                        # noqa: E402

from festpulse_ml.data.synth import SynthDataset                 # noqa: E402
from festpulse_ml.perception.bridge import episode_camera        # noqa: E402
from festpulse_ml.perception.posture import PostureRule          # noqa: E402

RAW_CONF, RAW_MAX = 0.01, 5000


def raw_detections(weights: Path, imgsz: int, image: Path, cache: Path | None, ep_dir: Path,
                   sensor: str, frame_idx: int, model_box: dict) -> np.ndarray:
    """(n, 5) x1 y1 x2 y2 conf, every box at conf >= RAW_CONF, from the cache when there."""
    path = None
    if cache is not None:
        live = rp.detection_cache_path(cache, ep_dir, sensor, imgsz, weights)
        path = live.with_name(live.stem + f"-raw{RAW_MAX}.jsonl")
        if path.exists():
            for raw in path.read_text(encoding="utf-8").splitlines():
                row = json.loads(raw)
                if row["frame_idx"] == frame_idx:
                    return np.array(row["boxes"], dtype=float).reshape(-1, 5)
    if imgsz not in model_box:
        from ultralytics import YOLO
        model_box[imgsz] = YOLO(str(weights))
    r = model_box[imgsz].predict(str(image), imgsz=imgsz, conf=RAW_CONF, max_det=RAW_MAX, classes=[0],
                                 verbose=False, device="cpu")[0]
    boxes = np.hstack([r.boxes.xyxy.numpy(), r.boxes.conf.numpy()[:, None]]) if len(r.boxes) else np.zeros((0, 5))
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"frame_idx": frame_idx, "boxes": np.round(boxes, 3).tolist()}) + "\n")
    return boxes


def iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU of every box of a (n, 4) with every box of b (m, 4)."""
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = lambda x: (x[:, 2] - x[:, 0]) * (x[:, 3] - x[:, 1])  # noqa: E731
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dataset", type=Path)
    p.add_argument("--split", type=Path, required=True)
    p.add_argument("--part", default="tuning")
    p.add_argument("--weights", type=Path, default=rp.DEFAULT_WEIGHTS)
    p.add_argument("--detections-cache", type=Path)
    p.add_argument("--conf", type=float, nargs="+", default=[0.25, 0.1, 0.05, 0.03, 0.02, 0.01])
    p.add_argument("--max-det", type=int, default=1000, help="the live detector's cap (bridge)")
    p.add_argument("--min-visible", type=float, default=0.3)
    p.add_argument("--iou", type=float, default=0.3, help="renderer-bounds boxes are loose")
    p.add_argument("--out", type=Path)
    args = p.parse_args()

    ds = SynthDataset(args.dataset)
    ids = yaml.safe_load(args.split.read_text(encoding="utf-8"))[args.part]
    rule = PostureRule()
    models: dict = {}
    # kind -> conf -> counters
    acc = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for n, eid in enumerate(ids, 1):
        ep = ds.episode(eid)
        for cam in ep.cameras:
            imgsz = 1280 if cam.kind == "drone" else 640
            for line in ds.labels(eid, cam.sensor_id):
                if not line.has_image:
                    continue
                image = ds.image_path(eid, cam.sensor_id, line.frame_idx)
                dets = raw_detections(args.weights, imgsz, image, args.detections_cache,
                                      ds.root / "episodes" / eid, cam.sensor_id, line.frame_idx, models)
                people = line.people
                if not people:
                    continue
                lab = np.array([q.bbox for q in people], dtype=float)
                is_down = np.array([q.posture == "down" for q in people])
                counted = is_down & (np.array([q.visible_frac for q in people]) >= args.min_visible)
                camera = episode_camera(cam, line.pose)
                order = np.argsort(-dets[:, 4])
                dets = dets[order]
                ov = iou(dets[:, :4], lab) if len(dets) else np.zeros((0, len(people)))
                best = ov.argmax(1) if len(dets) else np.zeros(0, int)
                hit = ov[np.arange(len(dets)), best] >= args.iou if len(dets) else np.zeros(0, bool)
                called = np.array([rule.is_down(tuple(d[:4]), camera) for d in dets], dtype=bool)
                for c in args.conf:
                    keep = np.flatnonzero(dets[:, 4] >= c)[: args.max_det]
                    a = acc[cam.kind][c]
                    a["images"] += 1
                    a["lying"] += int(counted.sum())
                    a["boxes"] += len(keep)
                    a["capped"] += int((dets[:, 4] >= c).sum() > args.max_det)
                    found = set(best[keep][hit[keep]].tolist())
                    down = set(best[keep][hit[keep] & called[keep]].tolist())
                    a["found"] += sum(1 for i in np.flatnonzero(counted) if i in found)
                    a["down"] += sum(1 for i in np.flatnonzero(counted) if i in down)
                    on_lying = hit[keep] & is_down[best[keep]]
                    a["false_down"] += int((called[keep] & ~on_lying).sum())
        print(f"  {n}/{len(ids)} {eid}", file=sys.stderr, flush=True)

    rows = []
    for kind in sorted(acc):
        for c in args.conf:
            a = acc[kind][c]
            rows.append({"kind": kind, "conf": c, "images": a["images"], "lying": a["lying"],
                         "found": round(a["found"] / max(a["lying"], 1), 3),
                         "down": round(a["down"] / max(a["lying"], 1), 3),
                         "false_down_per_image": round(a["false_down"] / max(a["images"], 1), 2),
                         "boxes_per_image": round(a["boxes"] / max(a["images"], 1)),
                         f"images_at_cap_{args.max_det}": a["capped"]})
    print(f"{args.part}: {len(ids)} stills · IoU {args.iou} · lying people with visible_frac >= {args.min_visible}"
          f" · max_det {args.max_det}")
    for r in rows:
        print(json.dumps(r))
    if args.out:
        args.out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


if __name__ == "__main__":
    main()
