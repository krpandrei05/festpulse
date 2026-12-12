"""What raised each false fall (diagnosis only: changes nothing).

    ml/.venv/bin/python ml/scripts/fall_diag.py <recording> [--source labels --jitter-px 2 --miss 0.05]

Runs the live chain as demo_check.py does. For every fallen_person incident that matches no
fallen_person event, it takes the lying-persistence candidate that raised it and prints the
track behind it while it was "down": its box (pixels), what the posture rule measured
(aspect, elevation, ground width across the view and length along it beyond a standing
person's), how many labelled people lie under the box, how long it stayed down and how far
it drifted on the ground. The same for the real falls, to compare.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]

import run_pipeline as rp                                        # noqa: E402
from demo_check import episodes, image_detectors, noisy, score   # noqa: E402

from festpulse_ml.perception.bridge import episode_camera       # noqa: E402
from festpulse_ml.perception.posture import PostureRule          # noqa: E402


def covered(box, people) -> int:
    """Labelled people whose box centre falls inside this box."""
    x1, y1, x2, y2 = box
    return sum(x1 <= (p.bbox[0] + p.bbox[2]) / 2 <= x2 and y1 <= (p.bbox[1] + p.bbox[3]) / 2 <= y2
               for p in people)


def describe(rows, posture: PostureRule) -> str:
    """rows: (t, box, camera, people, ground) of one track while down."""
    w = np.array([b[2] - b[0] for _, b, *_ in rows])
    h = np.array([b[3] - b[1] for _, b, *_ in rows])
    meas = [posture.measure(b, cam) for _, b, cam, *_ in rows]
    under = [covered(b, ppl) for _, b, _, ppl, _ in rows]
    g = np.array([gr for *_, gr in rows if gr is not None])
    drift = float(np.max(np.linalg.norm(g - g[0], axis=1))) if len(g) else float("nan")
    elev = np.median([m["elevation_deg"] for m in meas])
    across = [m["across_m"] for m in meas if "across_m" in m]
    along = [m["along_excess_m"] for m in meas if "along_excess_m" in m]
    return (f"down {rows[-1][0] - rows[0][0]:.1f} s ({len(rows)} obs), box {np.median(w):.0f}x{np.median(h):.0f} px"
            f" (aspect {np.median(w / h):.2f}), elevation {elev:.0f}°"
            + (f", across {np.median(across):.2f} m" if across else "")
            + (f", along-excess {np.median(along):.2f} m" if along else "")
            + f", people under box {min(under)}-{max(under)} (median {np.median(under):.0f}), drift {drift:.2f} m")


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("recordings", nargs="+", type=Path)
    a.add_argument("--source", choices=("images", "labels"), default="images")
    a.add_argument("--jitter-px", type=float, default=0.0)
    a.add_argument("--miss", type=float, default=0.0)
    a.add_argument("--tracker", choices=("ground", "bytetrack"), default="ground")
    a.add_argument("--weights", type=Path, default=rp.DEFAULT_WEIGHTS)
    a.add_argument("--imgsz", type=int)
    a.add_argument("--detections-cache", type=Path, help="folder of saved detections (see demo_check.py)")
    args = a.parse_args()
    posture = PostureRule()
    for path in args.recordings:
        for ds, e in episodes(path):
            ep = ds.episode(e)
            sensors = [c.sensor_id for c in ep.cameras]
            cams = {c.sensor_id: c for c in ep.cameras}
            if args.source == "labels":
                dets = {s: noisy(rp.label_detector(), args.jitter_px, args.miss, 0) for s in sensors}
            else:
                dets = {c.sensor_id: image_detectors(ds, e, c, args.weights, args.imgsz, args.detections_cache)
                        for c in ep.cameras}
            p = rp.Pipeline(ep, dets, rp.DEFAULT_ANALYZERS, None, posture, echo=lambda s: None,
                            activities="cyclic-motion@1", tracker=args.tracker)
            cands = []
            flow_candidate = p.flow.candidate

            def keep(c, now_ms):
                if rp._v(c.type) == "fallen_person":
                    cands.append((now_ms / 1000 - rp.EPOCH0, c))
                return flow_candidate(c, now_ms)
            p.flow.candidate = keep
            history: dict[tuple[str, int], list] = {}      # (sensor, track) -> [(t, box, cam, people, ground)]
            for step in rp.replay(ds, e, sensors, args.source):
                p.feed(step)
                cam = episode_camera(cams[step.sensor_id], step.line.pose)
                for o in p.latest[step.sensor_id].tracks:
                    if o.box.cls == "person_down":
                        history.setdefault((step.sensor_id, o.track_id), []).append(
                            (step.line.t, (o.box.x1, o.box.y1, o.box.x2, o.box.y2), cam, step.line.people, o.ground))
            p.finish()
            res = score(ds, e, p, 15.0, 5.0, 3.0)
            incs = [i for i in p.snapshot()["incidents"] if i["type"] == "fallen_person"]
            false_ids = {(round(t, 1), round(x, 1), round(y, 1)) for typ, t, x, y in res.false if typ == "fallen_person"}
            print(f"\n=== {e}: {len(incs)} fall incident(s), {len(false_ids)} false")
            for inc in sorted(incs, key=lambda i: i["t_first"]):
                is_false = (round(inc["t_first"], 1), round(inc["x"], 1), round(inc["y"], 1)) in false_ids
                c = min((c for t, c in cands if abs(t - inc["t_first"]) <= 1.0),
                        key=lambda c: math.dist(c.ground, (inc["x"], inc["y"])), default=None)
                print(f"-- {'FALSE' if is_false else 'real '} fall at t={inc['t_first']:.1f} s ({inc['x']:.1f}, {inc['y']:.1f})")
                if c is None:
                    print("   no candidate found")
                    continue
                for tid in c.track_ids:
                    rows = history.get((c.sensor_id, tid))
                    if rows:
                        print(f"   {c.sensor_id} track {tid}: " + describe(rows, posture))


if __name__ == "__main__":
    main()
