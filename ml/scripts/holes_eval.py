"""Score hole-events@1 on fp-synth-v3 clips from cached detections (no detector run here).

    python ml/scripts/holes_eval.py --dataset ~/festpulse-recordings/fp-synth-v3 \
        --cache ~/festpulse-cache/v3-g2 --split ~/festpulse-cache/v3-split.yaml --part tuning \
        [--conf 0.3] [--params '{"empty_frac": 0.35}'] [--truth]

Each image of each drone is one FrameObs: its cached boxes (the `-raw` file, every box at
conf >= 0.1, cut here at --conf) projected to the ground with the perception bridge's rule.
The analyzer runs at every image on the last window_s of images. --truth uses the labelled
people instead of detections (upper bound of the rule).

Scores, per episode (any drone counts):
- pits caught: a moshpit activity (any state) within radius + 3 m of a moshpit_normal event,
  from 3 s before its start to its end;
- incident pits: a moshpit in state "incident" near a moshpit_incident event during it;
  false incidents: "incident" near a pit before its incident starts, or in a normal-only pit;
- fights caught: a fight candidate within 4 m of a fight event, from its start to 2 s after;
- false holes: any output farther than radius + 4 m from every event of its episode
  ("dance": in an episode with events; "negative": in an episode without), counted per image.
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import pickle
from collections import defaultdict
from pathlib import Path

import yaml

from fp_contracts.ml import Box, FrameObs, IncidentType, SensorWindow, TrackObs
from festpulse_ml.perception.bridge import project
from festpulse_ml.perception.camera import Camera
from festpulse_ml.rules.holes import HoleEvents

PIT_EARLY_S, PIT_NEAR_M, FIGHT_LATE_S, FIGHT_NEAR_M, FALSE_M = 3.0, 3.0, 2.0, 4.0, 4.0


def image_lines(path: Path):
    with open(path) as f:
        for line in f:
            if '"has_image":true' in line or '"has_image": true' in line:
                yield json.loads(line)


def cached_boxes(cache: Path, ep: str, sensor: str) -> dict[int, list]:
    files = [p for p in glob.glob(str(cache / f"{ep}-*" / f"{sensor}-*-raw.jsonl"))]
    if not files:
        return {}
    out = {}
    with open(files[0]) as f:
        for line in f:
            d = json.loads(line)
            out[d["frame_idx"]] = d["boxes"]
    return out


def truth_lines(ds: Path, ep: str, sensor: str, store: Path | None) -> list[dict]:
    """Image lines with only what the scorer needs (pid, bbox, ground, posture), kept in store."""
    cached = store / f"{ep}-{sensor}.json" if store else None
    if cached and cached.exists():
        return json.load(open(cached))
    lines = [{"frame_idx": l["frame_idx"], "t": l["t"], "pose": l["pose"],
              "people": [{k: p[k] for k in ("pid", "bbox", "ground", "posture")} for p in l["people"]]}
             for l in image_lines(ds / "episodes" / ep / "cams" / sensor / "labels.jsonl")]
    if cached:
        store.mkdir(parents=True, exist_ok=True)
        json.dump(lines, open(cached, "w"))
    return lines


def sensor_frames(ds: Path, cache: Path, ep: str, cam: dict, fps: float, conf: float, truth: bool,
                  store: Path | None) -> list[FrameObs]:
    if store and not truth:
        kept = store / f"{ep}-{cam['sensor_id']}-{conf}.pkl"
        if kept.exists():
            return pickle.load(open(kept, "rb"))
        frames = _sensor_frames(ds, cache, ep, cam, fps, conf, truth, store)
        if frames:
            store.mkdir(parents=True, exist_ok=True)
            pickle.dump(frames, open(kept, "wb"))
        return frames
    return _sensor_frames(ds, cache, ep, cam, fps, conf, truth, store)


def _sensor_frames(ds: Path, cache: Path, ep: str, cam: dict, fps: float, conf: float, truth: bool,
                   store: Path | None) -> list[FrameObs]:
    boxes = {} if truth else cached_boxes(cache, ep, cam["sensor_id"])
    if not truth and not boxes:
        return []
    if truth:
        lines = truth_lines(ds, ep, cam["sensor_id"], store)
    elif cam.get("static_pose"):                     # no need to read the (large) labels
        pose = cam["static_pose"]
        lines = [{"frame_idx": k, "t": k / fps, "pose": pose} for k in sorted(boxes)]
    else:
        lines = image_lines(ds / "episodes" / ep / "cams" / cam["sensor_id"] / "labels.jsonl")
    frames = []
    for line in lines:
        k, t = line["frame_idx"], line["t"]
        if truth:
            tracks = [TrackObs(p["pid"], Box(*p["bbox"], 1.0, "person_down" if p["posture"] == "down" else "person"),
                               tuple(p["ground"]), 0.3) for p in line["people"]]
        else:
            if k not in boxes:
                continue
            camera = Camera.from_pose(cam["intrinsics"], line["pose"]["position"], line["pose"]["rotation"])
            tracks = []
            for i, (x1, y1, x2, y2, c, cls) in enumerate(boxes[k]):
                if c < conf:
                    continue
                box = Box(x1, y1, x2, y2, c, cls)
                ground, sigma = project(box, camera)
                if ground is not None:
                    tracks.append(TrackObs(i, box, ground, sigma))
        frames.append(FrameObs(ts=t, frame_id=k, tracks=tracks))
    return frames


def run_sensor(analyzer: HoleEvents, frames: list[FrameObs], sensor: str, height: float, size) -> list[tuple]:
    """(t, kind, state, x, y) per output, at every image."""
    out = []
    for i, f in enumerate(frames):
        win = [g for g in frames[:i + 1] if f.ts - g.ts <= analyzer.window_s]
        res = analyzer.analyze(SensorWindow(sensor, "zone", "rgb", height, size, win), None)
        for a in res.activities:
            out.append((f.ts, "moshpit", a.state, *a.center))
        for c in res.candidates:
            out.append((f.ts, c.type.value, "", *c.ground))
    return out


def score(events: list[dict], outs: list[tuple]) -> dict:
    s = defaultdict(int)
    def near(o, e, m):
        return e.get("center") and math.dist(o[3:5], e["center"]) <= (e.get("radius_m") or 0) + m
    for e in events:
        end = e.get("t_end") or 1e9
        if e["type"] == "moshpit_normal":
            s["pits"] += 1
            s["pits_caught"] += any(o[1] == "moshpit" and e["t_start"] - PIT_EARLY_S <= o[0] <= end
                                    and near(o, e, PIT_NEAR_M) for o in outs)
        elif e["type"] == "moshpit_incident":
            s["incident_pits"] += 1
            s["incident_caught"] += any(o[2] == "incident" and e["t_start"] <= o[0] <= end + 1
                                        and near(o, e, PIT_NEAR_M) for o in outs)
        elif e["type"] == "fight":
            s["fights"] += 1
            s["fights_caught"] += any(o[1] == IncidentType.FIGHT.value and e["t_start"] <= o[0] <= end + FIGHT_LATE_S
                                      and near(o, e, FIGHT_NEAR_M) for o in outs)
    pits = [e for e in events if e["type"] == "moshpit_normal"]
    inc = [e for e in events if e["type"] == "moshpit_incident"]
    for o in outs:
        if o[2] == "incident":
            ok = any(e["t_start"] <= o[0] and near(o, e, PIT_NEAR_M) for e in inc)
            if not ok and any(near(o, e, PIT_NEAR_M) for e in pits):
                s["false_incident"] += 1
        if o[1] == IncidentType.FIGHT.value and any(near(o, e, PIT_NEAR_M) for e in pits):
            s["fight_on_pit"] += 1
        if not any(near(o, e, FALSE_M) for e in events if e.get("center")):
            kind = "pit" if o[1] == "moshpit" else o[1]
            s[f"false_{kind}_{'dance' if events else 'negative'}"] += 1
    return s


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--split", type=Path, required=True)
    p.add_argument("--part", choices=["tuning", "verification"], required=True)
    p.add_argument("--conf", type=float, default=0.3)
    p.add_argument("--params", default="{}")
    p.add_argument("--truth", action="store_true")
    p.add_argument("--store", type=Path, help="folder to keep loaded frames in, for repeated runs")
    p.add_argument("--sensors", default="", help="sensor-id prefixes, e.g. drone-c (default: all)")
    p.add_argument("--episodes", default="", help="comma-separated subset")
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args()
    eps = yaml.safe_load(open(a.split))[a.part]
    if a.episodes:
        eps = [e for e in eps if e in a.episodes.split(",")]
    analyzer = HoleEvents(**json.loads(a.params))
    total, images = defaultdict(int), 0
    for ep in eps:
        meta = json.load(open(a.dataset / "episodes" / ep / "episode.json"))
        events = [e for e in meta["events"] if e["type"] != "flight_from_point"]
        outs, seen = [], 0
        for cam in meta["cameras"]:
            if a.sensors and not cam["sensor_id"].startswith(tuple(a.sensors.split(","))):
                continue
            frames = sensor_frames(a.dataset, a.cache, ep, cam, meta["fps"], a.conf, a.truth, a.store)
            images += len(frames)
            seen += len(frames)
            outs += run_sensor(analyzer, frames, cam["sensor_id"], cam["height_m"], (cam["width"], cam["height"]))
        if not seen:
            print(ep, "no cached detections, skipped")
            continue
        s = score([e for e in events if e["type"] != "fallen_person"], outs)
        s["episodes"] = 1
        s["episodes_false"] = int(any(k.startswith("false_") and v for k, v in s.items() if k != "false_incident"))
        for k, v in s.items():
            total[k] += v
        if a.verbose:
            print(ep, sorted({e["type"] for e in events}), dict(s))
    total["images"] = images
    print(json.dumps(dict(sorted(total.items()))))


if __name__ == "__main__":
    main()
