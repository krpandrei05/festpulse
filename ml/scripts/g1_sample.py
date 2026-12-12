"""G1 on simulator frames: how well detectors trained on real images see Unity's people.

Usage:
    python ml/scripts/g1_sample.py contracts/dataset-sample \
        --detector ml/models/fp-person-det/0.1.0/weights.pt --pose yolo11n-pose.pt --baseline yolo11n.pt \
        --captures ml/results/g1 --jsonl g1.jsonl

For every camera of every episode and every model, at 640 and 1280: recall and precision at
confidence 0.25 and AP50 (same code as G0), at IoU 0.5 and 0.3 (the labels' boxes are
renderer bounds, a little looser than a tight box, which matters for 8 px people), the
median person height in pixels, and CPU time per image (pre-processing + forward pass +
NMS, median, first image left out as warm-up). For the pose model also PCK: of the
keypoints the label marks visible, the share predicted (conf >= 0.5) within 0.2 x the
person's box height, over the people it found.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics import YOLO

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.eval.metrics import ImageResult, detection_metrics, iou

SIZES = (640, 1280)


def _cpu_name() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown CPU"


def _pck(people, boxes, kpts, conf_threshold: float = 0.25) -> tuple[int, int]:
    """(hit, total) visible label keypoints, over people matched at IoU 0.5."""
    hit = total = 0
    used: set[int] = set()
    for p in people:
        box = tuple(p.bbox)
        best, best_iou = None, 0.5
        for j, (b, c) in enumerate(boxes):
            if j in used or c < conf_threshold:
                continue
            o = iou(box, b)
            if o >= best_iou:
                best, best_iou = j, o
        if best is None:
            continue
        used.add(best)
        tol = 0.2 * (box[3] - box[1])
        for (x, y, v), (px, py, pc) in zip(p.kp or [], kpts[best]):
            if v != 2:
                continue
            total += 1
            hit += pc >= 0.5 and float(np.hypot(px - x, py - y)) <= tol
    return hit, total


def run(model: YOLO, images, imgsz: int, threads: int) -> dict:
    torch.set_num_threads(threads)
    results, ms, pck_hit, pck_total = [], [], 0, 0
    for path, people in images:
        r = model.predict(str(path), imgsz=imgsz, conf=0.001, classes=[0], max_det=1000,
                          device="cpu", verbose=False)[0]
        preds = [(tuple(map(float, b)), float(c))
                 for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
        results.append(ImageResult(preds=preds, people=[tuple(p.bbox) for p in people], ignored=[]))
        ms.append(sum(r.speed.values()))
        if r.keypoints is not None:
            kp = np.concatenate([r.keypoints.xy.numpy(), r.keypoints.conf.numpy()[..., None]], axis=-1)
            h, t = _pck(people, preds, kp.tolist())
            pck_hit, pck_total = pck_hit + h, pck_total + t
    m50, m30 = detection_metrics(results, 0.5), detection_metrics(results, 0.3)
    return {
        "people": m50.n_people,
        "recall@0.25": round(m50.recall, 3), "precision@0.25": round(m50.precision, 3),
        "ap50": round(m50.ap50, 3),
        "recall@0.25_iou0.3": round(m30.recall, 3), "precision@0.25_iou0.3": round(m30.precision, 3),
        "ap_iou0.3": round(m30.ap50, 3),
        "pck@0.2": round(pck_hit / pck_total, 3) if pck_total else None,
        "cpu_ms_per_image_median": round(statistics.median(ms[1:] or ms), 1),
    }


def capture(model: YOLO, path: Path, people, imgsz: int, out: Path, crop: bool) -> None:
    """Labels in green, the model's people at conf >= 0.25 in red."""
    r = model.predict(str(path), imgsz=imgsz, conf=0.25, classes=[0], max_det=1000,
                      device="cpu", verbose=False)[0]
    img = r.orig_img.copy()
    for p in people:
        x0, y0, x1, y1 = map(round, p.bbox)
        cv2.rectangle(img, (x0, y0), (x1, y1), (0, 200, 0), 1)
    for x0, y0, x1, y1 in r.boxes.xyxy.tolist():
        cv2.rectangle(img, (round(x0) - 1, round(y0) - 1), (round(x1) + 1, round(y1) + 1), (0, 0, 255), 1)
    if crop:   # drone frames: zoom on the crowd, people are ~9 px tall
        xs = [v for p in people for v in (p.bbox[0], p.bbox[2])]
        ys = [v for p in people for v in (p.bbox[1], p.bbox[3])]
        x0, x1 = max(0, int(min(xs)) - 20), min(img.shape[1], int(max(xs)) + 20)
        y0, y1 = max(0, int(min(ys)) - 20), min(img.shape[0], int(max(ys)) + 20)
        img = cv2.resize(img[y0:y1, x0:x1], None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
    text = f"{path.parent.parent.name} {imgsz}px  green: label  red: {len(r.boxes)} detected (conf>=0.25)"
    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
    cv2.rectangle(img, (0, 0), (w + 16, h + 16), (0, 0, 0), -1)
    cv2.putText(img, text, (8, h + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), img, [cv2.IMWRITE_JPEG_QUALITY, 90])


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("dataset")
    p.add_argument("--detector", required=True)
    p.add_argument("--pose", default="yolo11n-pose.pt")
    p.add_argument("--baseline", default="yolo11n.pt", help="COCO-pretrained detector, the G1 reference")
    p.add_argument("--threads", type=int, default=os.cpu_count() // 2 or 1,
                   help="torch CPU threads (default: physical cores on SMT machines)")
    p.add_argument("--captures", type=Path, help="folder for the two annotated frames")
    p.add_argument("--jsonl")
    args = p.parse_args()

    ds = SynthDataset(args.dataset)
    models = {"yolo11n": YOLO(args.baseline), "fp-person-det-0.1.0": YOLO(args.detector),
              "yolo11n-pose": YOLO(args.pose)}
    rows = []
    for ep_id in ds.episode_ids(None):
        for cam in ds.episode(ep_id).cameras:
            images = [(ds.image_path(ep_id, cam.sensor_id, line.frame_idx), line.people)
                      for line in ds.labels(ep_id, cam.sensor_id) if line.has_image]
            heights = [p.bbox[3] - p.bbox[1] for _, ppl in images for p in ppl]
            for name, model in models.items():
                for imgsz in SIZES:
                    row = {"episode": ep_id, "sensor": cam.sensor_id, "camera": cam.kind,
                           "height_m": cam.height_m, "model": name, "imgsz": imgsz,
                           "images": len(images), "person_px_median": round(statistics.median(heights), 1),
                           **run(model, images, imgsz, args.threads),
                           "cpu": _cpu_name(), "threads": args.threads}
                    rows.append(row)
                    print(json.dumps(row), flush=True)
            if args.captures and images:
                imgsz = 1280 if cam.kind == "drone" else 640
                path, people = images[len(images) // 2]
                capture(models["fp-person-det-0.1.0"], path, people, imgsz,
                        args.captures / f"g1-{ep_id}-{cam.sensor_id}-{cam.kind}-{imgsz}.jpg",
                        crop=cam.kind == "drone")
    if args.jsonl:
        Path(args.jsonl).write_text("".join(json.dumps(r) + "\n" for r in rows))


if __name__ == "__main__":
    main()
