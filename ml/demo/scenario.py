"""A synthetic demo episode seen by a tethered drone like drone-t1-rgb (no Unity needed).

90 s, labels at 5 fps (the edge's rate). About 300 people at irregular spots in the
14 x 11.5 m in front of the barrier, denser towards the stage (~0.9/m² at the back,
packed against the barrier: about 3.3/m² on the smoothed ground map, under the 4/m² that
would raise a density incident), each swaying a little at their own pace. A circle pit is open in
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
BARRIER_BAND_M, BARRIER_D = 3.0, 6.0          # packed against the barrier (not thinned)
TARGET_PEOPLE = 380
# after the first drop (~11 s) the crowd pushes towards the barrier in one small patch: the people
# within SURGE_R of a point on the barrier close in on it (most at the middle, none at the edge),
# slowly and all the same way (under the rule's 0.3 m/s, so no turbulence), and the ground map
# there climbs from ~3 to ~4.5 /m²: attention, never critical. Then they ease back.
SURGE_AT, SURGE_R, SURGE_SQUEEZE = (-4.0, 32.6), 6.0, 0.3
SURGE_T = (13.0, 30.0, 36.0, 46.0)             # start, full, start easing, eased
SURGE_NEWCOMERS = 60                           # from behind the crowd into the patch


DRONE_HEIGHT_M, DRONE_PITCH_DEG, DRONE_VFOV_DEG = 14.0, -50.0, 44.0   # like drone-t1-rgb


def drone_camera(look_at: tuple[float, float] = (0.0, 29.0), height_m: float = DRONE_HEIGHT_M,
                 pitch_deg: float = DRONE_PITCH_DEG, vfov_deg: float = DRONE_VFOV_DEG) -> dict:
    """A tethered drone camera facing north, its optical axis on look_at (config/sensors.yaml
    drone-t1-rgb: 14 m up, pitch -50°, vfov 44°, 1280x720). Pose: camera-to-site, OpenCV axes."""
    p = math.radians(pitch_deg)
    x = np.array([1.0, 0.0, 0.0])
    z = np.array([0.0, math.cos(p), math.sin(p)])
    y = np.cross(z, x)
    r = np.stack([x, y, z], axis=1)
    w = math.sqrt(1 + r[0, 0] + r[1, 1] + r[2, 2]) / 2
    quat = [(r[2, 1] - r[1, 2]) / (4 * w), (r[0, 2] - r[2, 0]) / (4 * w), (r[1, 0] - r[0, 1]) / (4 * w), w]
    f = 360 / math.tan(math.radians(vfov_deg / 2))
    back = height_m / math.tan(-p)
    return {"kind": "tethered", "intrinsics": {"fx": f, "fy": f, "cx": 640.0, "cy": 360.0, "width": 1280, "height": 720},
            "height_m": height_m, "position": [look_at[0], look_at[1] - back, height_m], "rotation": quat}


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
    if y > y1 - BARRIER_BAND_M:                              # pressed against the barrier
        return max(d, BARRIER_D * max(0.3, side) * (1 - (y1 - y) / BARRIER_BAND_M * 0.5))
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


def _surge(t: float) -> float:
    """How far the push has got: 0 before, 1 at its height, back to 0 once eased (linear)."""
    t0, t1, t2, t3 = SURGE_T
    u = 0.0 if t <= t0 else 1.0 if t1 <= t <= t2 else (t - t0) / (t1 - t0) if t < t1 else max(0.0, 1 - (t - t2) / (t3 - t2))
    return u


def _shifted(at: tuple, by: tuple[float, float], u: float) -> tuple:
    x, y, *rest = at
    return (x + by[0] * u, y + by[1] * u, *rest)                 # the sway goes on, shifted


def write_demo(root: Path, seed: int = 7) -> tuple[Path, str]:
    cam = drone_camera()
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

    # the push towards the barrier (not the faller: he falls where he stands)
    for k, (x, y) in enumerate(spots):
        d = math.dist((x, y), SURGE_AT)
        if d < SURGE_R and 1000 + k != faller and math.dist((x, y), PIT) > PIT_RING_R + 0.5:
            k_in = SURGE_SQUEEZE * (1 - d / SURGE_R)
            by = ((SURGE_AT[0] - x) * k_in, (SURGE_AT[1] - y) * k_in)
            people[1000 + k] = (lambda move, by: lambda t: _shifted(move(t), by, _surge(t)))(people[1000 + k], by)

    # people from behind the crowd press forward into the patch: their own ids, 600..
    slots = [(SURGE_AT[0] + dx + rng.uniform(-.12, .12), SURGE_AT[1] + dy + rng.uniform(-.12, .12))
             for dx in np.arange(-2.4, 2.41, 0.48) for dy in np.arange(-1.6, 1.61, 0.48)]
    slots = [q for q in slots if math.dist(q, PIT) > PIT_RING_R + 0.5 and q[1] < AREA[3]][:SURGE_NEWCOMERS]
    for i, (tx, ty) in enumerate(slots):
        hx, hy = rng.uniform(-6.0, -1.5), AREA[1] - 0.5 - rng.uniform(0.0, 2.0)   # just behind the crowd
        sway = (lambda x, y, ph: lambda t: (x + 0.06 * math.sin(4 * t + ph), y, "upright"))(hx, hy, rng.uniform(0, 6.3))
        people[600 + i] = (lambda move, by: lambda t: _shifted(move(t), by, _surge(t)))(sway, (tx - hx, ty - hy))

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
