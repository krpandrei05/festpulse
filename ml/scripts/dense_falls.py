"""Falls in a dense crowd from cached detections: G2's person_down class vs the box-shape rule.

A fall is declared when a person_down box is seen in >= N consecutive images of one camera
(fp-synth-v3: the patrol drone at 1 fps, the tethered drone at 0.5 fps), each within
--radius-m on the ground of the one before. `--source g2` takes the detector's person_down
boxes (conf >= --conf); `--source shape` takes every box and asks PostureRule (the live
server's rule) whether it is lying; `--source oracle` takes the labelled lying people (the
ceiling that images at this rate allow). Declarations from all cameras of a clip within --near-m
of an earlier one are the same fall.

Truth: every fallen_person event, and every fall inside a moshpit event (`falls`: a mosher
down for t_down..t_up, then up again). Caught: a declaration within --near-m of where the
person lay, between t_down and t_down + --fall-s. False: a declaration that matches no fall
(any time after its t_down, within --near-m). False ones are split by clip type and by
place: within 15 m of the clip's events (fight or pit) or out in the dancing crowd.

    ml/.venv/bin/python ml/scripts/dense_falls.py <dataset> --split S.yaml --part tuning \
        --cache ~/festpulse-cache/v3-g2 --weights W --source g2 --n 3
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import run_pipeline as rp                                                  # noqa: E402
from festpulse_ml.perception.bridge import Box, project    # noqa: E402
from festpulse_ml.perception.camera import Camera                          # noqa: E402
from festpulse_ml.perception.posture import PostureRule                    # noqa: E402


def read_labels(path: Path, pids: set[int]):
    """Image lines (t, frame_idx, pose) and, from every line, where the given people stand."""
    images, where = [], defaultdict(list)          # pid -> [(t, ground, posture)]
    with path.open(encoding="utf-8") as f:
        for raw in f:
            line = json.loads(raw)
            if line["has_image"]:
                down = [p["ground"] for p in line["people"] if p["posture"] == "down" and p["visible_frac"] >= 0.3]
                images.append((line["t"], line["frame_idx"], line["pose"], down))
            for p in line["people"]:
                if p["pid"] in pids:
                    where[p["pid"]].append((line["t"], p["ground"], p["posture"]))
    return images, where


def truth(ep: dict, where) -> list[dict]:
    """Falls to catch: fallen_person events and moshpit falls, with where the person lay."""
    out = []
    for ev in ep["events"]:
        if ev["type"] == "fallen_person":
            for pid in ev["person_ids"]:
                out.append({"kind": "fallen_person", "pid": pid, "t_down": ev["t_start"], "t_up": ev.get("t_end")})
        for fl in ev.get("falls", []):
            out.append({"kind": f"pit_fall ({ev['type']})", "pid": fl["pid"], "t_down": fl["t_down"], "t_up": fl["t_up"]})
    for f in out:
        pts = [g for t, g, _ in where.get(f["pid"], []) if t >= f["t_down"] and (f["t_up"] is None or t <= f["t_up"])]
        f["at"] = tuple(pts[len(pts) // 2]) if pts else (tuple(ev["center"]) if ev.get("center") else None)
        f["down_s"] = (f["t_up"] if f["t_up"] is not None else ep["duration_s"]) - f["t_down"]
    return out


def candidates(boxes, cam: Camera, source: str, conf: float, posture: PostureRule):
    for x1, y1, x2, y2, c, cls in boxes:
        if source == "g2":
            if cls == "person_down" and c >= conf:
                yield (x1, y1, x2, y2)
        elif c >= conf and posture.is_down((x1, y1, x2, y2), cam):
            yield (x1, y1, x2, y2)


def declare(seq, n, radius):
    """seq: [(t, ground points or None when the image is missing)] of one camera.
    Returns [(t_declared, t_first, ground)]."""
    chains, out = [], []                                   # chain: [ground, count, t_first, declared]
    for t, pts in seq:
        if pts is None:
            chains = []                                     # no image (frame removed): the run breaks
            continue
        new = []
        for g in pts:
            best = min(chains, key=lambda ch: math.dist(ch[0], g), default=None)
            if best is not None and math.dist(best[0], g) <= radius:
                ch = [g, best[1] + 1, best[2], best[3]]
            else:
                ch = [g, 1, t, False]
            if ch[1] >= n and not ch[3]:
                out.append((t, ch[2], g))
                ch[3] = True
            new.append(ch)
        chains = new
    return out


def clip(eid: str, args) -> dict:
    """The expensive part, once per clip: lying candidates on the ground per image, and truth."""
    posture = PostureRule()
    ep_dir = args.dataset / "episodes" / eid
    ep = json.loads((ep_dir / "episode.json").read_text())
    types = sorted({e["type"] for e in ep["events"]})
    pids = {pid for e in ep["events"] for pid in e.get("person_ids", [])}
    seqs, where, n_down = {}, defaultdict(list), 0
    for c in ep["cameras"]:
        images, w = read_labels(ep_dir / "cams" / c["sensor_id"] / "labels.jsonl", pids)
        for pid, v in w.items():
            where[pid] += v
        path = rp.detection_cache_path(args.cache, ep_dir, c["sensor_id"], args.imgsz, args.weights)
        if args.file == "raw":
            path = path.with_name(path.stem + "-raw.jsonl")
        dets = {r["frame_idx"]: r["boxes"] for r in map(json.loads, path.read_text().splitlines())}
        seq = []
        for t, k, pose, down in images:
            if k not in dets:
                seq.append((t, None))
                continue
            if args.source == "oracle":                 # the simulator's own lying people: the ceiling
                seq.append((t, [tuple(g) for g in down]))
                continue
            cam = Camera.from_pose(c["intrinsics"], pose["position"], pose["rotation"])
            n_down += sum(b[5] == "person_down" for b in dets[k])
            pts = []
            for b in candidates(dets[k], cam, args.source, args.conf, posture):
                g, _ = project(Box(*b, conf=1.0, cls="person_down"), cam)
                if g is not None:
                    pts.append(g)
            seq.append((t, pts))
        seqs[c["sensor_id"]] = seq
    for pts in where.values():
        pts.sort()
    return {"eid": eid, "ctype": "negative" if not types else "+".join(types), "seqs": seqs,
            "falls": truth(ep, where), "spots": [tuple(e["center"]) for e in ep["events"] if e.get("center")],
            "n_person_down_boxes": n_down}


def score(clips: list[dict], n: int, radius: float, near_m: float, fall_s: float, verbose: bool) -> dict:
    caught, total, false, ctypes = Counter(), Counter(), Counter(), Counter()
    for cl in clips:
        ctypes[cl["ctype"]] += 1
        decl = sorted((td, tf, g, s) for s, seq in cl["seqs"].items() for td, tf, g in declare(seq, n, radius))
        merged = []
        for d in decl:
            if not any(math.dist(d[2], m[2]) <= near_m for m in merged):
                merged.append(d)
        used = set()
        for f in cl["falls"]:
            total[f["kind"]] += 1
            hit = [i for i, d in enumerate(merged) if f["at"] is not None and math.dist(d[2], f["at"]) <= near_m
                   and f["t_down"] <= d[0] <= f["t_down"] + fall_s]
            if hit:
                caught[f["kind"]] += 1
                used.update(hit)
            if verbose:
                print(f"{cl['eid']} {f['kind']} pid {f['pid']} down {f['down_s']:.1f} s: {'CAUGHT' if hit else 'missed'}")
        for i, d in enumerate(merged):
            if i in used or any(f["at"] is not None and math.dist(d[2], f["at"]) <= near_m and d[0] >= f["t_down"]
                                for f in cl["falls"]):
                continue                                    # a catch, or a late / repeated one: not false
            place = "near event" if any(math.dist(d[2], s) <= 15 for s in cl["spots"]) else "dancing crowd"
            false[(cl["ctype"], place)] += 1
            if verbose:
                print(f"{cl['eid']} FALSE at t={d[0]:.0f} s {d[2]} ({d[3]}, {place})")
    return {"n": n, "radius_m": radius, "caught": {k: f"{caught[k]}/{total[k]}" for k in sorted(total)},
            "false": {f"{k[0]} | {k[1]}": v for k, v in sorted(false.items())}, "false_total": sum(false.values()),
            "clips": dict(ctypes)}


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("dataset", type=Path)
    a.add_argument("--split", type=Path, required=True)
    a.add_argument("--part", default="tuning")
    a.add_argument("--cache", type=Path, required=True)
    a.add_argument("--weights", type=Path, required=True)
    a.add_argument("--imgsz", type=int, default=1280)
    a.add_argument("--file", choices=("raw", "live"), default="raw",
                   help="raw: every box >= conf 0.1; live: the server's top 1000")
    a.add_argument("--source", choices=("g2", "shape", "oracle"), default="g2",
                   help="oracle: labelled people lying and >= 30%% visible (checks the scoring, and the ceiling)")
    a.add_argument("--conf", type=float, default=0.25)
    a.add_argument("--n", type=int, nargs="+", default=[3], help="one or more N to compare")
    a.add_argument("--radius-m", type=float, default=1.5)
    a.add_argument("--near-m", type=float, default=3.0)
    a.add_argument("--fall-s", type=float, default=15.0)
    a.add_argument("--jobs", type=int, default=4)
    a.add_argument("--save", type=Path, help="append one JSON line per N")
    a.add_argument("-v", action="store_true")
    args = a.parse_args()
    eps = yaml.safe_load(args.split.read_text())[args.part]
    with ProcessPoolExecutor(args.jobs) as pool:
        clips = list(pool.map(clip, eps, [args] * len(eps)))
    n_down = sum(c["n_person_down_boxes"] for c in clips)
    for n in args.n:
        res = {"part": args.part, "source": args.source, "file": args.file, "conf": args.conf,
               "person_down_boxes_in_cache": n_down,
               **score(clips, n, args.radius_m, args.near_m, args.fall_s, args.v)}
        print(json.dumps(res))
        if args.save:
            with args.save.open("a") as f:
                f.write(json.dumps(res) + "\n")


if __name__ == "__main__":
    main()
