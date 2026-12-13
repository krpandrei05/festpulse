"""Where a fight is lost, stage by stage (diagnosis only: changes nothing).

    ml/.venv/bin/python ml/scripts/fight_diag.py <recording> [<recording> ...]

For every `fight` event of each episode (episode.json, as Unity writes it), per camera:
1. detector: of the fighters' labelled boxes (visible >= 30%) during the fight, the share a
   detection covers at IoU >= 0.5 (and >= 0.3);
2. tracker: how many track ids each fighter gets, and its longest unbroken track;
3. asym-motion: in each 4 s window the rule sees during the fight (every 0.5 s), the
   fighters' track features and the first test they fail, then what the rule outputs.
The chain is the one demo_check.py and server.py --live run.
"""

from __future__ import annotations

import argparse
import collections
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]

import run_pipeline as rp                                        # noqa: E402
from demo_check import episodes, image_detectors                 # noqa: E402

from festpulse_ml.perception.posture import PostureRule          # noqa: E402
from festpulse_ml.rules.asym_motion import AsymMotion            # noqa: E402
from festpulse_ml.rules.tracks import clusters, series           # noqa: E402


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def why_not(s, rule: AsymMotion, floor: float) -> str:
    """The first agitation test a track fails (the order of tracks.agitated)."""
    if s.span_s < 0.4 * rule.window_s:
        return "short track"
    if s.speed < rule.agitated_speed:
        return "slow"
    if s.straightness > rule.max_straightness:
        return "travelling"
    if s.spread < rule.min_spread_m:
        return "small spread"
    if s.spread < rule.above_crowd * floor:
        return "under crowd floor"
    return "agitated"


def diagnose(ds, episode_id: str, source: str, weights: Path, imgsz: int | None,
             cache_dir: Path | None = None) -> None:
    ep = ds.episode(episode_id)
    fights = [e for e in ep.events if e.type == "fight"]
    if not fights:
        print(f"{episode_id}: no fight event")
        return
    sensors = [c.sensor_id for c in ep.cameras]
    kinds = {c.sensor_id: c.kind for c in ep.cameras}
    raw: dict[tuple[str, int], list] = {}

    def recording(sensor, det):
        def f(step):
            boxes = det(step)
            raw[(sensor, step.line.frame_idx)] = boxes
            return boxes
        return f
    if source == "labels":
        dets = {s: recording(s, rp.label_detector()) for s in sensors}
    else:
        dets = {c.sensor_id: recording(c.sensor_id, image_detectors(ds, episode_id, c, weights, imgsz, cache_dir))
                for c in ep.cameras}
    p = rp.Pipeline(ep, dets, rp.DEFAULT_ANALYZERS, None, PostureRule(), echo=lambda s: None)
    tracked: dict[tuple[str, int], list] = {}
    windows: list[tuple[float, object]] = []
    last_tick = None
    for step in rp.replay(ds, episode_id, sensors, source):
        p.feed(step)
        tracked[(step.sensor_id, step.line.frame_idx)] = p.latest[step.sensor_id].tracks
        t = step.line.t
        if last_tick is None or t - last_tick >= 0.5:
            last_tick = t
            if any(e.t_start <= t <= (e.t_end or ep.duration_s) + 1 for e in fights):
                windows.append((t, p._windows(rp.EPOCH0 + t)))
    p.finish()
    rule = AsymMotion()
    print(f"\n=== {episode_id}: {len(fights)} fight(s), cameras "
          + ", ".join(f"{s} ({kinds[s]})" for s in sensors))
    for ev in fights:
        end = ev.t_end if ev.t_end is not None else ep.duration_s
        fighters = set(ev.person_ids)
        print(f"-- fight {ev.t_start:.1f}-{end:.1f} s, people {sorted(fighters)}")
        for s in sensors:
            lines = [l for l in ds.labels(episode_id, s) if ev.t_start <= l.t <= end
                     and (source == "labels" or l.has_image)]
            seen = hit5 = hit3 = 0
            ids: dict[int, list] = collections.defaultdict(list)       # pid -> [(t, track id)]
            for l in lines:
                dets = raw.get((s, l.frame_idx), [])
                trs = tracked.get((s, l.frame_idx), [])
                for person in l.people:
                    if person.pid not in fighters or person.visible_frac < 0.3:
                        continue
                    seen += 1
                    best = max((iou(person.bbox, (b.x1, b.y1, b.x2, b.y2)) for b in dets), default=0.0)
                    hit5 += best >= 0.5
                    hit3 += best >= 0.3
                    match = max(trs, key=lambda o: iou(person.bbox, (o.box.x1, o.box.y1, o.box.x2, o.box.y2)),
                                default=None)
                    if match is not None and iou(person.bbox, (match.box.x1, match.box.y1,
                                                               match.box.x2, match.box.y2)) >= 0.3:
                        ids[person.pid].append((l.t, match.track_id))
            if not seen:
                print(f"   {s}: fighters not in view")
                continue
            print(f"   {s} ({kinds[s]}): detector recall {hit5 / seen:.0%} at IoU 0.5, {hit3 / seen:.0%} at 0.3"
                  f" ({seen} fighter boxes)")
            for pid in sorted(fighters):
                runs = ids.get(pid, [])
                n_ids = len({tid for _, tid in runs})
                longest, cur, prev = 0.0, 0.0, None
                for (t0, a), (t1, b) in zip(runs, runs[1:]):
                    cur = cur + (t1 - t0) if (a == b and t1 - t0 <= 1.0) else 0.0
                    longest = max(longest, cur)
                print(f"     fighter {pid}: {n_ids} track id(s), longest unbroken {longest:.1f} s,"
                      f" tracked in {len(runs)}/{sum(1 for l in lines for q in l.people if q.pid == pid and q.visible_frac >= 0.3)} frames")
            motion = kinds[s] in rp.MOTION_KINDS
            reasons, outputs = collections.Counter(), collections.Counter()
            feats = []
            for t, ws in windows:
                if not ev.t_start <= t <= end + 1:
                    continue
                w = next((x for x in ws if x.sensor_id == s), None)
                if w is None:
                    continue
                w = replace(w, frames=[f for f in w.frames if f.ts >= w.frames[-1].ts - rule.window_s])
                tr = series(w)
                fighter_ids = {tid for pid in fighters for (tt, tid) in ids.get(pid, []) if t - 4 <= tt <= t}
                all_tracks = list(tr.values())
                means = np.array([x.mean_xy for x in all_tracks]) if all_tracks else np.zeros((0, 2))
                spreads = np.array([x.spread for x in all_tracks]) if all_tracks else np.zeros(0)
                agit = []
                for tid in fighter_ids & set(tr):
                    x = tr[tid]
                    near = np.linalg.norm(means - x.mean_xy, axis=1) <= rule.crowd_m
                    floor = min(float(np.median(spreads[near])), 0.5) if near.sum() >= 5 else 0.0
                    r = why_not(x, rule, floor)
                    reasons[r] += 1
                    feats.append((x.span_s, x.speed, x.straightness, x.spread, floor))
                    if r == "agitated":
                        agit.append(x)
                cands = rule.analyze(w, None).candidates
                near_fight = [c for c in cands if set(c.track_ids) & fighter_ids]
                if near_fight:
                    outputs["fight candidate"] += 1
                elif len(agit) < rule.group_min:
                    outputs[f"{len(agit)} fighter track(s) agitated, need {rule.group_min}"] += 1
                else:
                    outputs["agitated, but grouped wrong or too many agitated around"] += 1
            if feats:
                f = np.array(feats)
                print(f"     asym-motion{'' if motion else ' (NOT run on this camera kind live)'}:"
                      f" fighter-track tests {dict(reasons)}")
                print(f"       features median: span {np.median(f[:, 0]):.1f} s, speed {np.median(f[:, 1]):.2f} m/s,"
                      f" straightness {np.median(f[:, 2]):.2f}, spread {np.median(f[:, 3]):.2f} m,"
                      f" crowd floor {np.median(f[:, 4]):.2f} m")
                print(f"       windows: {dict(outputs)}")
    incs = [(i["type"], i["t_first"]) for i in p.snapshot()["incidents"]]
    print(f"   incidents raised: {incs}")


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("recordings", nargs="+", type=Path)
    a.add_argument("--source", choices=("images", "labels"), default="images")
    a.add_argument("--weights", type=Path, default=rp.DEFAULT_WEIGHTS)
    a.add_argument("--imgsz", type=int)
    a.add_argument("--detections-cache", type=Path, help="folder of saved detections (see demo_check.py)")
    args = a.parse_args()
    for path in args.recordings:
        for ds, e in episodes(path):
            diagnose(ds, e, args.source, args.weights, args.imgsz, args.detections_cache)


if __name__ == "__main__":
    main()
