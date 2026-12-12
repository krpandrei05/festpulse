"""Ground map stand-in (central §6.4 item 2) and density-threshold@1 on moshpits."""

import math

import numpy as np
import pytest
from fp_contracts.ml import Box, FrameObs, TrackObs

from festpulse_ml.perception.ground_map import GroundMapper, footprint_bounds
from festpulse_ml.perception.camera import Camera
from festpulse_ml.registry import load


def frame(ts, points, start_id=0):
    return FrameObs(ts, 0, [TrackObs(start_id + i, Box(0, 0, 1, 1, 0.9, "person"), (float(x), float(y)), 0.5)
                            for i, (x, y) in enumerate(points)])


def test_density_is_people_per_m2_smoothed_over_3x3_and_unseen_cells_are_nan():
    m = GroundMapper("z", (0, 0, 10, 10))                   # 5 x 5 cells of 2 m
    seen = np.ones((5, 5), bool)
    seen[:, 4] = False
    g = m.grid(10.0, {"s": [frame(10.0, [(5.0, 5.0)] * 36)]}, {"s": seen})   # 36 people in cell (2, 2)
    assert g.density[2, 2] == pytest.approx(9.0 / 9)        # 9 /m² spread over its 3x3
    assert g.density[0, 0] == 0.0 and np.isnan(g.density[2, 4])


def test_velocity_comes_from_track_motion_over_a_second():
    m = GroundMapper("z", (0, 0, 10, 10))
    seen = np.ones((5, 5), bool)
    frames = [frame(10.0 + k * 0.2, [(1.0 + 0.3 * k, 5.0)]) for k in range(6)]   # 1.5 m/s east
    g = m.grid(11.0, {"s": frames}, {"s": seen})
    r, c = 2, int((frames[-1].tracks[0].ground[0]) // 2)
    assert g.velocity[r, c] == pytest.approx([1.5, 0.0], abs=1e-4)
    assert np.isnan(g.velocity[0, 0]).all()


def test_the_best_covering_sensor_owns_a_cell_so_nobody_is_counted_twice():
    m = GroundMapper("z", (0, 0, 4, 4))
    seen = np.ones((2, 2), bool)
    sharp = frame(5.0, [(1.0, 1.0)])
    blurry = FrameObs(5.0, 0, [TrackObs(0, Box(0, 0, 1, 1, 0.9, "person"), (1.0, 1.0), 2.0)])
    g = m.grid(5.0, {"a": [sharp], "b": [blurry]}, {"a": seen, "b": seen})
    # one person in a 2 x 2 map: 0.25 /m² in its cell, 1/4 of that in each smoothed cell;
    # counted by both sensors it would be twice that
    assert g.density == pytest.approx(np.full((2, 2), 0.0625))


def test_a_sensor_without_coverage_yet_is_left_out():
    m = GroundMapper("z", (0, 0, 4, 4))
    g = m.grid(5.0, {"a": [frame(5.0, [(1.0, 1.0)])], "b": []}, {"a": np.ones((2, 2), bool)})
    assert g.density == pytest.approx(np.full((2, 2), 0.0625))


def test_footprint_bounds_cover_what_a_camera_sees():
    cam = Camera.from_pose({"fx": 600, "fy": 600, "cx": 640, "cy": 360}, (0, -6, 10),
                           (0.0, 0.0, 0.0, 1.0))
    with pytest.raises(ValueError):                           # looking straight up: no ground
        footprint_bounds([(cam, 1280, 720)])


# --- density-threshold@1 on a dense crowd with a moshpit (ground level, no camera) ----------

def run_density(people, seconds=30.0, fps=5.0, half=11.0):
    m = GroundMapper("z", (-half, -half, half, half))
    seen = {"s": np.ones((m.rows, m.cols), bool)}
    rule, frames, grids, levels = load("density-threshold@1"), [], [], []
    for k in range(int(seconds * fps)):
        t = 1000.0 + k / fps
        frames = (frames + [frame(t, [f(k / fps) for f in people])])[-8:]
        if k % int(fps):
            continue
        grids = [g for g in grids + [m.grid(t, {"s": frames}, seen)] if t - g.ts <= 15]
        levels += [(k / fps, c.evidence["level"]) for c in rule.analyze(grids, None)]
    return levels


def crowd(density, r0, r1, rng, sway=0.1):
    n = int(density * math.pi * (r1 ** 2 - r0 ** 2))
    r = np.sqrt(rng.uniform(r0 ** 2, r1 ** 2, n))
    a = rng.uniform(0, 2 * math.pi, n)
    ph = rng.uniform(0, 2 * math.pi, n)
    return [(lambda x, y, p: lambda t: (x + sway * math.sin(3 * t + p), y))(x, y, p)
            for x, y, p in zip(r * np.cos(a), r * np.sin(a), ph)]


def circle_pit(n=15, r=3.0, speed=2.5):
    return [(lambda a0: lambda t: (r * math.cos(a0 + speed / r * t), r * math.sin(a0 + speed / r * t)))(
        2 * math.pi * i / n) for i in range(n)]


def test_a_normal_circle_pit_in_a_crowd_at_4_5_per_m2_is_never_critical():
    rng = np.random.default_rng(0)
    levels = run_density(circle_pit() + crowd(4.5, 4.5, 6.5, rng) + crowd(4.0, 6.5, 10.0, rng))
    assert 3.0 not in {lvl for _, lvl in levels}


def test_a_crowd_held_at_5_5_per_m2_is_critical_after_10_s():
    rng = np.random.default_rng(0)
    levels = run_density(crowd(5.5, 0.0, 9.0, rng), seconds=14.0)
    first = min(t for t, lvl in levels if lvl == 3.0)
    assert 10.0 <= first <= 11.0
