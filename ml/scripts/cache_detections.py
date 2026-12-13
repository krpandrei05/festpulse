"""Run a detector once over every image of a simulator dataset and save the boxes.

Two files per episode and camera, in <out>/<episode>-<episode.json sha256[:10]>/:
- <sensor>-<imgsz>-<weights sha256[:12]>-raw.jsonl: conf >= 0.1, up to 30000 boxes (a dense drone frame has ~10,000), both
  classes, so other thresholds can be applied later;
- <sensor>-<imgsz>-<weights sha256[:12]>.jsonl: the live server's boxes (conf >= 0.1, top
  1000 by conf), the file run_pipeline.image_detector / --detections-cache reads.
One line per image: {"frame_idx": int, "boxes": [[x1, y1, x2, y2, conf, cls], ...]}, pixels
of the full image. Images already in a file are skipped, so a run can be resumed.

    python ml/scripts/cache_detections.py <dataset root> <out> --weights W --imgsz 1280 \
        [--jobs 3] [--episodes ep-0001 ...]   (episodes run in the order given)
"""
from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_pipeline as rp  # noqa: E402

RAW_CONF, RAW_MAX, LIVE_CONF, LIVE_MAX = 0.1, 30000, 0.1, 1000


def done(path: Path) -> set[int]:
    """Frames already in a file; a line cut short by a stopped run is dropped from the file."""
    if not path.exists():
        return set()
    rows = []
    for r in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(r))
        except json.JSONDecodeError:
            pass
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return {r["frame_idx"] for r in rows}


def one_episode(ep_dir: str, out: str, weights: str, imgsz: int, threads: int) -> int:
    import torch
    torch.set_num_threads(threads)
    from ultralytics import YOLO
    model = None
    ep_dir, n = Path(ep_dir), 0
    for cam_dir in sorted((ep_dir / "cams").iterdir()):
        frames = sorted((cam_dir / "frames").glob("*.jpg"))
        if not frames:
            continue
        live = rp.detection_cache_path(Path(out), ep_dir, cam_dir.name, imgsz, Path(weights))
        raw = live.with_name(live.stem + "-raw.jsonl")
        live.parent.mkdir(parents=True, exist_ok=True)
        have = done(raw) & done(live)
        for f in frames:
            k = int(f.stem)
            if k in have:
                continue
            if model is None:
                model = YOLO(weights)
            r = model.predict(str(f), imgsz=imgsz, conf=RAW_CONF, max_det=RAW_MAX, device="cpu",
                              verbose=False)[0]
            boxes = [[round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2), round(c, 4), model.names[int(k_)]]
                     for (x1, y1, x2, y2), c, k_ in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(),
                                                        r.boxes.cls.tolist())]
            boxes.sort(key=lambda b: -b[4])
            with raw.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"frame_idx": k, "boxes": boxes}) + "\n")
            with live.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"frame_idx": k, "boxes": [b for b in boxes if b[4] >= LIVE_CONF][:LIVE_MAX]}) + "\n")
            n += 1
    return n


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("dataset", type=Path)
    a.add_argument("out", type=Path)
    a.add_argument("--weights", type=Path, required=True)
    a.add_argument("--imgsz", type=int, default=1280)
    a.add_argument("--jobs", type=int, default=3)
    a.add_argument("--episodes", nargs="*")
    args = a.parse_args()
    eps = sorted(p for p in (args.dataset / "episodes").iterdir() if p.is_dir())
    if args.episodes:                                   # in the order given
        eps = [args.dataset / "episodes" / e for e in args.episodes]
    threads = max(1, (os.cpu_count() or 4) // args.jobs)
    with ProcessPoolExecutor(args.jobs) as pool:
        futs = {pool.submit(one_episode, str(p), str(args.out), str(args.weights), args.imgsz, threads): p.name
                for p in eps}
        total = 0
        for fut in futs:
            total += fut.result()
            print(f"{futs[fut]} done ({total} images so far)", flush=True)


if __name__ == "__main__":
    main()
