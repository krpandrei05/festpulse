"""Write a §11 episode into a folder at the pace it was recorded, to test --live.

    ml/.venv/bin/python ml/demo/feed_live.py contracts/dataset-sample ep-0001 /tmp/live --repeat 5

Each label line is appended when its time comes, its frame written first (as the simulator
should), so a reader never sees a line whose image is missing. --repeat plays the episode
again with times and frame numbers shifted, for a longer run.
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

from festpulse_ml.data.synth import SynthDataset


def feed(ds: SynthDataset, episode_id: str, out: Path, repeat: int = 1, speed: float = 1.0) -> None:
    ep = ds.episode(episode_id)
    out.mkdir(parents=True, exist_ok=True)
    period = ep.duration_s
    lines = []
    for k in range(repeat):
        for cam in ep.cameras:
            (out / "cams" / cam.sensor_id / "frames").mkdir(parents=True, exist_ok=True)
            n = len(ds.labels(episode_id, cam.sensor_id))
            for line in ds.labels(episode_id, cam.sensor_id):
                lines.append((line.t + k * period, cam.sensor_id, line, line.frame_idx + k * n))
    lines.sort(key=lambda x: (x[0], x[1]))
    meta = json.loads(ep.model_dump_json())
    meta["duration_s"] = period * repeat
    (out / "episode.json").write_text(json.dumps(meta), encoding="utf-8")
    files = {cam.sensor_id: (out / "cams" / cam.sensor_id / "labels.jsonl").open("a", encoding="utf-8")
             for cam in ep.cameras}
    start = time.monotonic()
    try:
        for t, sensor, line, frame_idx in lines:
            wait = t / speed - (time.monotonic() - start)
            if wait > 0:
                time.sleep(wait)
            if line.has_image:
                src = ds.image_path(episode_id, sensor, line.frame_idx)
                tmp = out / "cams" / sensor / "frames" / f".{frame_idx:06d}{src.suffix}"
                shutil.copyfile(src, tmp)
                tmp.rename(tmp.with_name(f"{frame_idx:06d}{src.suffix}"))    # appears whole
            row = json.loads(line.model_dump_json())
            row.update(frame_idx=frame_idx, t=round(t, 3))
            files[sensor].write(json.dumps(row) + "\n")
            files[sensor].flush()
    finally:
        for f in files.values():
            f.close()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("dataset")
    p.add_argument("episode")
    p.add_argument("out", type=Path)
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--speed", type=float, default=1.0)
    args = p.parse_args()
    feed(SynthDataset(args.dataset), args.episode, args.out, args.repeat, args.speed)


if __name__ == "__main__":
    main()
