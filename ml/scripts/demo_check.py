"""One number sheet for the live demo: every Unity recording through the live chain.

    ml/.venv/bin/python ml/scripts/demo_check.py <recording> [<recording> ...]
    ml/.venv/bin/python ml/scripts/demo_check.py --sets ml/scripts/demo_sets.yaml --save after.json --baseline before.json

A recording is an episode folder (…/episodes/ep-live, with episode.json and cams/) or a
dataset root holding episodes/. Each episode runs as `ml/demo/server.py --live` runs it:
images through fp-person-det (1280 for kind "drone", 640 otherwise), ByteTrack, the
bridge, the runner's analyzers and central's flow. Its episode.json events are the truth:

- a fall / fight is caught when an incident of its type starts within `--fall-s` /
  `--fight-s` of the event's start and within `--near-m` of the people in it;
- every other incident is false: per minute of recording, and fights per 10 minutes.

`--sets` names sets of recordings (tune on one, check on another): {set: [paths]}.
`--baseline` compares with a saved run and exits 1 when any figure got worse: nothing
goes to main if a figure drops.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml
from fp_contracts.ml import Box

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]

import run_pipeline as rp                                        # noqa: E402

from festpulse_ml.data.synth import SynthDataset                 # noqa: E402
from festpulse_ml.perception.posture import PostureRule          # noqa: E402

LIVE_ANALYZERS = rp.DEFAULT_ANALYZERS


@dataclass
class Result:
    episode: str
    minutes: float
    falls: list = field(default_factory=list)      # (t_start, latency_s | None)
    fights: list = field(default_factory=list)
    false: list = field(default_factory=list)      # (type, t_first, x, y)


def episodes(path: Path) -> list[tuple[SynthDataset, str]]:
    """(dataset, episode id) for an episode folder or a dataset root."""
    path = Path(path)
    if (path / "episode.json").exists():
        return [(SynthDataset(path.parent.parent), path.name)]
    ds = SynthDataset(path)
    return [(ds, e) for e in ds.episode_ids()]


def event_place(ds: SynthDataset, ep, event, image_lines_only: bool = False) -> tuple[float, float] | None:
    """Where an event is: its centre, or the mean ground of its people at its start."""
    if event.center is not None:
        return tuple(event.center)
    for cam in ep.cameras:
        lines = [l for l in ds.labels(ep.episode_id, cam.sensor_id) if l.has_image or not image_lines_only]
        line = min(lines, key=lambda l: abs(l.t - event.t_start), default=None)
        pts = [p.ground for p in (line.people if line else []) if p.pid in event.person_ids]
        if pts:
            return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    return None


def run_episode(ds: SynthDataset, episode_id: str, source: str = "images",
                analyzers: str = LIVE_ANALYZERS, weights: Path = rp.DEFAULT_WEIGHTS,
                imgsz: int | None = None, jitter_px: float = 0.0, miss: float = 0.0,
                seed: int = 0, tracker: str = "ground", cache_dir: Path | None = None,
                image_lines_only: bool = False, min_visible: float = 0.0) -> rp.Pipeline:
    ep = ds.episode(episode_id)
    sensors = [c.sensor_id for c in ep.cameras]
    if source == "labels":
        detectors = {s: noisy(rp.label_detector(min_visible=min_visible), jitter_px, miss, seed)
                     for s in sensors}
    else:
        detectors = {c.sensor_id: image_detectors(ds, episode_id, c, weights, imgsz, cache_dir)
                     for c in ep.cameras}
    p = rp.Pipeline(ep, detectors, analyzers, None, PostureRule(), echo=lambda s: None,
                    activities="cyclic-motion@1", tracker=tracker)
    for step in rp.replay(ds, episode_id, sensors, source, image_lines_only):
        p.feed(step)
    p.finish()
    return p


def image_detectors(ds: SynthDataset, episode_id: str, cam, weights: Path, imgsz: int | None,
                    cache_dir: Path | None):
    """The live server's detector for one camera (1280 for kind "drone", 640 otherwise),
    read from the detection cache when one is given."""
    size = imgsz or (1280 if cam.kind == "drone" else 640)
    return rp.image_detector(weights, size, cache_dir, ds.root / "episodes" / episode_id, cam.sensor_id)


def noisy(detect, jitter_px: float, miss: float, seed: int):
    """Label boxes as a detector gives them: edges shaking jitter_px (1.8 px measured with
    fp-person-det on Unity frames from a fixed camera) and a share of people missed."""
    if not jitter_px and not miss:
        return detect
    rng = np.random.default_rng(seed)

    def f(step):
        return [Box(b.x1 + rng.normal(0, jitter_px), b.y1 + rng.normal(0, jitter_px),
                    b.x2 + rng.normal(0, jitter_px), b.y2 + rng.normal(0, jitter_px), b.conf, b.cls)
                for b in detect(step) if rng.random() >= miss]
    return f


def score(ds: SynthDataset, episode_id: str, p: rp.Pipeline, fall_s: float, fight_s: float,
          near_m: float, image_lines_only: bool = False) -> Result:
    ep = ds.episode(episode_id)
    incidents = sorted(p.snapshot()["incidents"], key=lambda i: i["t_first"] if i["t_first"] is not None else 1e9)
    used: set[str] = set()
    res = Result(episode_id, ep.duration_s / 60)
    for kind, limit, out in (("fallen_person", fall_s, res.falls), ("fight", fight_s, res.fights)):
        for ev in (e for e in ep.events if e.type == kind):
            at = event_place(ds, ep, ev, image_lines_only)
            hit = next((i for i in incidents if i["id"] not in used and i["type"] == kind
                        and i["t_first"] is not None and ev.t_start <= i["t_first"] <= ev.t_start + limit
                        and (at is None or math.dist((i["x"], i["y"]), at) <= near_m + i["sigma"])), None)
            if hit:
                used.add(hit["id"])
            out.append((ev.t_start, None if hit is None else round(hit["t_first"] - ev.t_start, 1)))
    for i in incidents:
        if i["id"] in used:
            continue
        # a late or displaced report of a real event is not a false alarm, just not a catch
        real = any(e.type == i["type"] and i["t_first"] is not None
                   and e.t_start <= i["t_first"] <= (e.t_end if e.t_end is not None else ep.duration_s) + 10
                   for e in ep.events)
        if not real:
            res.false.append((i["type"], i["t_first"], i["x"], i["y"]))
    return res


def totals(results: list[Result]) -> dict:
    minutes = sum(r.minutes for r in results)
    falls = [x for r in results for x in r.falls]
    fights = [x for r in results for x in r.fights]
    false = [x for r in results for x in r.false]
    return {"falls_caught": sum(l is not None for _, l in falls), "falls": len(falls),
            "fights_caught": sum(l is not None for _, l in fights), "fights": len(fights),
            "false_per_min": round(len(false) / minutes, 3) if minutes else 0.0,
            "false_fights_per_10min": round(10 * sum(t == "fight" for t, *_ in false) / minutes, 3) if minutes else 0.0,
            "minutes": round(minutes, 2)}


# higher is better for these, lower for the rest
BETTER_HIGHER = {"falls_caught", "fights_caught"}
COMPARED = ("falls_caught", "fights_caught", "false_per_min", "false_fights_per_10min")


def worse(now: dict, before: dict) -> list[str]:
    out = []
    for k in COMPARED:
        if k not in before:
            continue
        if (now[k] < before[k]) if k in BETTER_HIGHER else (now[k] > before[k] + 1e-9):
            out.append(f"{k}: {before[k]} -> {now[k]}")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("recordings", nargs="*", type=Path)
    p.add_argument("--sets", type=Path, help="yaml {set name: [recording paths]}")
    p.add_argument("--source", choices=("images", "labels"), default="images")
    p.add_argument("--analyzers", default=LIVE_ANALYZERS)
    p.add_argument("--weights", type=Path, default=rp.DEFAULT_WEIGHTS)
    p.add_argument("--imgsz", type=int, help="force one input size (default: as server.py --live)")
    p.add_argument("--detections-cache", type=Path,
                   help="folder of saved detections: the detector runs once per recording and camera")
    p.add_argument("--jitter-px", type=float, default=0.0, help="labels source: box edge noise, px")
    p.add_argument("--miss", type=float, default=0.0, help="labels source: share of boxes dropped")
    p.add_argument("--tracker", choices=("bytetrack", "ground"), default="ground")
    p.add_argument("--image-lines-only", action="store_true",
                   help="labels source: only lines with an image (fp-synth-v1: 1 frame/s)")
    p.add_argument("--min-visible", type=float, default=0.0,
                   help="labels source: drop people less visible than this (0.3 as for G2)")
    p.add_argument("--split", type=Path, help="split yaml (split_tuning.py): its parts become sets")
    p.add_argument("--dataset", type=Path, help="dataset root the --split episodes are in")
    p.add_argument("--parts", nargs="*", default=["tuning"], help="--split parts to run")
    p.add_argument("--fall-s", type=float, default=15.0, help="a fall is caught within this of its start")
    p.add_argument("--fight-s", type=float, default=5.0, help="a fight is caught within this of its start")
    p.add_argument("--near-m", type=float, default=3.0)
    p.add_argument("--save", type=Path)
    p.add_argument("--baseline", type=Path)
    args = p.parse_args()

    sets = yaml.safe_load(args.sets.read_text(encoding="utf-8")) if args.sets else {}
    if args.recordings:
        sets = {**sets, "given": [str(r) for r in args.recordings]}
    if args.split:
        split = yaml.safe_load(args.split.read_text(encoding="utf-8"))
        root = args.dataset or p.error("--split needs --dataset")
        sets = {**sets, **{part: [str(root / "episodes" / e) for e in split[part]] for part in args.parts}}
    if not sets:
        p.error("give recordings or --sets")
    report = {}
    for name, paths in sets.items():
        results = []
        for path in paths:
            for ds, e in episodes(Path(path)):
                started = time.monotonic()
                pipe = run_episode(ds, e, args.source, args.analyzers, args.weights, args.imgsz,
                                   args.jitter_px, args.miss, tracker=args.tracker,
                                   cache_dir=args.detections_cache,
                                   image_lines_only=args.image_lines_only, min_visible=args.min_visible)
                r = score(ds, e, pipe, args.fall_s, args.fight_s, args.near_m, args.image_lines_only)
                ds.labels.cache_clear()     # a dense clip's labels are ~2 GB parsed per camera
                results.append(r)
                lat = lambda xs: " ".join("–" if l is None else f"{l:g}s" for _, l in xs) or "none"  # noqa: E731
                print(f"  [{name}] {e}: {r.minutes:.1f} min · falls {lat(r.falls)} · fights {lat(r.fights)}"
                      f" · false {len(r.false)} {[(t, ts) for t, ts, *_ in r.false]}"
                      f" ({time.monotonic() - started:.0f} s)", flush=True)
        t = totals(results)
        report[name] = t
        print(f"[{name}] falls {t['falls_caught']}/{t['falls']} · fights {t['fights_caught']}/{t['fights']}"
              f" (≤ {args.fight_s:g} s) · false alarms {t['false_per_min']}/min"
              f" · false fights {t['false_fights_per_10min']}/10 min · {t['minutes']} min"
              + (" · 1 frame/s (image lines only)" if args.image_lines_only else ""))
    if args.save:
        args.save.write_text(json.dumps(report, indent=1), encoding="utf-8")
    if args.baseline:
        before = json.loads(args.baseline.read_text(encoding="utf-8"))
        drops = [f"[{n}] {d}" for n in report if n in before for d in worse(report[n], before[n])]
        if drops:
            print("WORSE than baseline:\n  " + "\n  ".join(drops))
            sys.exit(1)
        print("no figure worse than baseline")


if __name__ == "__main__":
    main()
