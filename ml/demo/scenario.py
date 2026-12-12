"""A synthetic demo episode seen by the sample's fixed camera (no Unity needed).

90 s, labels at 5 fps (the edge's rate). About 300 people at irregular spots in the
14 x 11.5 m in front of the barrier, denser towards the stage (~0.9/m² at the back,
~4/m² at the barrier), each swaying a little at their own pace. A circle pit is open in
the middle: 8 runners inside a ring of ~4.5/m² (the pit-edge density of the check in
ml/tests/test_ground_map.py). Events:
- 25 s: a person in the crowd falls (incident at ~31 s);
- 38-46 s: two people fight at the side of the crowd (incident at ~41 s);
- 55 s: a runner goes down inside the pit (pit turns incident at ~58 s, fall at ~61 s).
Both falls lie across the camera's view (the box-shape rule's good case). Replay it with
--source labels.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.data.synth_writer import write_dataset

REPO = Path(__file__).resolve().parents[2]
EPISODE = "demo-pit"
DURATION_S, FPS = 90.0, 5.0
AREA = (-7.0, 23.0, 7.0, 34.5)                 # x0, y0, x1, y1: the crowd, barrier at y = 35
PIT, PIT_OPEN_R, PIT_RING_R = (-0.5, 29.0), 2.5, 4.0
RUNNERS, RUN_R, RUN_SPEED = 8, 1.5, 2.0
CROWD_FALL_T, PIT_FALL_T = 25.0, 55.0
CROWD_FALL_NEAR = (4.5, 32.0)
FIGHT_T = (38.0, 46.0)
FIGHT_AT = (4.5, 24.5)
MIN_GAP_M = 0.33
TARGET_PEOPLE = 300


def _sample_fixed_camera() -> dict:
    ds = SynthDataset(REPO / "contracts" / "dataset-sample")
    cam = {c.sensor_id: c for c in ds.episode("ep-0001").cameras}["c0"]
    line = ds.labels("ep-0001", "c0")[0]
    return {"kind": cam.kind, "intrinsics": cam.intrinsics.model_dump(), "height_m": cam.height_m,
            "position": list(line.pose.position), "rotation": list(line.pose.rotation)}


def _across(cam, x, y):
    return math.atan2(y - cam["position"][1], x - cam["position"][0]) + math.pi / 2


def target_density(x: float, y: float, crowd_scale: float = 1.0) -> float:
    """People per m² wanted at (x, y); crowd_scale thins the crowd, never the pit's ring."""
    x0, y0, x1, y1 = AREA
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return 0.0
    front = ((y - y0) / (y1 - y0)) ** 1.5
    side = min(1.0, (x - x0) / 2.0, (x1 - x) / 2.0)          # thinner at the sides
    d = (0.6 + 3.4 * front) * max(0.3, side) * crowd_scale
    r = math.dist((x, y), PIT)
    if r < PIT_OPEN_R:
        return 0.0                                           # the open pit
    if r < PIT_RING_R:
        return max(d, 4.7)                                   # pushed together around it
    return d


def _scale_for(n: int, cell: float = 0.5) -> float:
    """crowd_scale giving about n people (the pit's ring stays at its density)."""
    x0, y0, x1, y1 = AREA
    xs, ys = np.arange(x0, x1, cell) + cell / 2, np.arange(y0, y1, cell) + cell / 2
    def total(k):
        return sum(target_density(x, y, k) for x in xs for y in ys) * cell * cell
    lo, hi = 0.0, 1.0
    for _ in range(25):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if total(mid) < n else (lo, mid)
    return (lo + hi) / 2


def crowd_spots(rng: np.random.Generator, n: int = TARGET_PEOPLE) -> np.ndarray:
    """About n irregular positions following target_density, never closer than MIN_GAP_M."""
    x0, y0, x1, y1 = AREA
    k = _scale_for(n)
    cell = 1.0
    spots: list[tuple[float, float]] = []
    for gx in np.arange(x0, x1, cell):
        for gy in np.arange(y0, y1, cell):
            want = target_density(gx + cell / 2, gy + cell / 2, k) * cell * cell
            n = int(want) + (rng.random() < want - int(want))
            for _ in range(n):
                for _try in range(30):
                    p = (gx + rng.random() * cell, gy + rng.random() * cell)
                    if target_density(*p, k) > 0 and all(math.dist(p, q) >= MIN_GAP_M for q in spots[-80:]):
                        spots.append(p)
                        break
    return np.array(spots)


def write_demo(root: Path, seed: int = 7) -> tuple[Path, str]:
    cam = _sample_fixed_camera()
    rng = np.random.default_rng(seed)
    spots = crowd_spots(rng)
    spots = spots[[math.dist(p, FIGHT_AT) > 1.2 for p in spots]]           # room for the fight
    people = {}
    for k, (x, y) in enumerate(spots):
        amp, freq, ang, ph = rng.uniform(0.03, 0.12), rng.uniform(0.4, 1.1), rng.uniform(0, math.pi), rng.uniform(0, 6.3)
        ux, uy = math.cos(ang), math.sin(ang)
        people[1000 + k] = (lambda x, y, a, w, ux, uy, ph: lambda t: (
            x + a * ux * math.sin(w * t + ph), y + a * uy * math.sin(w * t + ph), "upright"))(
            float(x), float(y), amp, 2 * math.pi * freq, ux, uy, ph)

    faller = 1000 + int(np.argmin([math.dist(s, CROWD_FALL_NEAR) for s in spots]))
    fx, fy = map(float, spots[faller - 1000])
    sway = people[faller]
    people[faller] = lambda t: (fx, fy, "down", _across(cam, fx, fy)) if t >= CROWD_FALL_T else sway(t)

    def runner(a0):
        w = RUN_SPEED / RUN_R
        return lambda t: (PIT[0] + RUN_R * math.cos(a0 + w * t), PIT[1] + RUN_R * math.sin(a0 + w * t), "upright")
    for i in range(RUNNERS):
        people[200 + i] = runner(2 * math.pi * i / RUNNERS)
    gx, gy = people[200](PIT_FALL_T)[:2]
    run0 = people[200]
    people[200] = lambda t: (gx, gy, "down", _across(cam, gx, gy)) if t >= PIT_FALL_T else run0(t)

    def brawler(x, y, phase):
        def f(t):
            if not FIGHT_T[0] <= t < FIGHT_T[1]:
                return (x, y, "upright")
            return (x + 0.5 * math.sin(2 * math.pi * 1.3 * t + phase),
                    y + 0.4 * math.cos(2 * math.pi * 1.7 * t + 2 * phase), "upright")
        return f
    people[400] = brawler(FIGHT_AT[0] - 0.4, FIGHT_AT[1], 0.0)
    people[401] = brawler(FIGHT_AT[0] + 0.4, FIGHT_AT[1], 2.0)

    pit_ids = list(range(200, 200 + RUNNERS))
    events = [
        {"type": "moshpit_normal", "t_start": 0.0, "t_end": PIT_FALL_T, "center": list(PIT),
         "radius_m": PIT_RING_R, "person_ids": pit_ids},
        {"type": "fallen_person", "t_start": CROWD_FALL_T, "t_end": DURATION_S, "person_ids": [faller]},
        {"type": "fight", "t_start": FIGHT_T[0], "t_end": FIGHT_T[1], "person_ids": [400, 401]},
        {"type": "moshpit_incident", "t_start": PIT_FALL_T, "t_end": DURATION_S, "center": list(PIT),
         "radius_m": PIT_RING_R, "person_ids": pit_ids},
        {"type": "fallen_person", "t_start": PIT_FALL_T, "t_end": DURATION_S, "person_ids": [200]},
    ]
    write_dataset(root, {EPISODE: (people, events)}, duration_s=DURATION_S, fps=FPS, camera=cam)
    return root, EPISODE
