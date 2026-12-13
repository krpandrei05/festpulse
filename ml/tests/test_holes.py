"""hole-events@1 on synthetic crowds: one image = one FrameObs of ground points."""

from __future__ import annotations

import math

import numpy as np

from fp_contracts.ml import Box, FrameObs, IncidentType, SensorWindow, TrackObs
from festpulse_ml.registry import load
from festpulse_ml.rules.holes import HoleEvents, density_map, find_holes

T0 = 1_765_564_800.0
SIZE = 50.0                       # crowd square, metres
C = (25.0, 25.0)                  # where the event is


def crowd(density: float, seed: int, *, hole_r: float = 0.0, ring: bool = False,
          centre=C) -> list[tuple[float, float]]:
    """Jittered grid at `density` people/m² over the square, nobody within hole_r of centre.
    ring: the people of the hole, plus as many again, packed in a 2 m band around it (a
    moshpit's audience); otherwise they leave."""
    rng = np.random.default_rng(seed)
    step = 1 / math.sqrt(density)
    g = np.arange(step / 2, SIZE, step)
    xy = np.stack(np.meshgrid(g, g), -1).reshape(-1, 2) + rng.normal(0, 0.15 * step, (len(g) ** 2, 2))
    d = np.hypot(*(xy - centre).T)
    out = xy[d > hole_r]
    if ring:
        n = 2 * int(np.sum(d <= hole_r)) + int(density * math.pi * ((hole_r + 2) ** 2 - hole_r ** 2) * 0.3)
        a, r = rng.uniform(0, 2 * np.pi, n), hole_r + rng.uniform(0.2, 2.0, n)
        out = np.vstack([out, np.column_stack([centre[0] + r * np.cos(a), centre[1] + r * np.sin(a)])])
    return [tuple(p) for p in out]


def frame(k: int, people, down=(), dt: float = 2.0) -> FrameObs:
    tracks = [TrackObs(i, Box(0, 0, 8, 16, 0.8, "person"), (float(x), float(y)), 0.5)
              for i, (x, y) in enumerate(people)]
    tracks += [TrackObs(10_000 + i, Box(0, 0, 16, 8, 0.8, "person_down"), (float(x), float(y)), 0.5)
               for i, (x, y) in enumerate(down)]
    return FrameObs(ts=T0 + k * dt, frame_id=k, tracks=tracks)


def window(frames) -> SensorWindow:
    return SensorWindow("drone-c1-rgb", "main-front", "rgb", 80.0, (2560, 1440), frames)


def run(frames, **params):
    return HoleEvents(**params).analyze(window(frames), None)


def test_registered():
    a = load("hole-events@1")
    assert (a.name, a.version, a.method) == ("hole-events", "1", "rule")


def test_uniform_crowd_has_no_hole():
    for seed in range(5):
        dens, origin = density_map(np.array(crowd(1.5, seed)), 1.0, 0.7)
        assert find_holes(dens, origin, 1.0) == []


def test_pit_hole_is_found_round_and_centred():
    dens, origin = density_map(np.array(crowd(1.5, 0, hole_r=3.5, ring=True)), 1.0, 0.7)
    holes = find_holes(dens, origin, 1.0)
    assert len(holes) == 1
    h = holes[0]
    assert math.dist((h.x, h.y), C) < 1.0
    assert 4.0 <= h.diameter_m <= 8.0 and h.roundness > 0.6 and h.ring_closed >= 0.9


def test_edge_of_the_crowd_is_not_a_hole():
    """A bay cut into the crowd from outside is open on one side: not closed by crowd."""
    pts = [p for p in crowd(1.5, 1) if not (p[0] < 8 and abs(p[1] - 25) < 4)]
    dens, origin = density_map(np.array(pts), 1.0, 0.7)
    assert find_holes(dens, origin, 1.0) == []


def test_a_gap_without_a_dense_ring_is_not_a_pit():
    """A structure's footprint: the crowd around it is as dense as anywhere else."""
    frames = [frame(k, crowd(1.5, k, hole_r=4.0)) for k in range(3)]
    assert run(frames).activities == []


def test_normal_moshpit():
    frames = [frame(k, crowd(1.5, k, hole_r=4.0, ring=True)) for k in range(4)]
    out = run(frames)
    assert out.candidates == []
    assert [a.state for a in out.activities] == ["normal"]
    assert math.dist(out.activities[0].center, C) < 1.0


def test_a_pit_must_last_persist_s():
    """Images every 2 s: a pit on the last two images has existed 2 s, on three 4 s.
    Images every 1 s: four images make 3 s."""
    pit = lambda k, dt: frame(k, crowd(1.5, k, hole_r=4.0, ring=True), dt=dt)
    empty = lambda k, dt: frame(k, crowd(1.5, k), dt=dt)
    assert run([empty(0, 2.0), pit(1, 2.0), pit(2, 2.0)]).activities == []
    assert len(run([empty(0, 2.0), pit(1, 2.0), pit(2, 2.0), pit(3, 2.0)]).activities) == 1
    assert run([empty(0, 1.0), pit(1, 1.0), pit(2, 1.0), pit(3, 1.0)]).activities == []
    assert len(run([pit(k, 1.0) for k in range(4)]).activities) == 1


def test_a_pit_that_moves_more_than_persist_m_starts_again():
    frames = [frame(k, crowd(1.5, k, hole_r=4.0, ring=True, centre=(25.0 + 3 * k, 25.0))) for k in range(3)]
    assert run(frames).activities == []


def test_brief_fall_in_a_pit_stays_normal():
    """A mosher down on one image only, then up: still a normal pit."""
    frames = [frame(k, crowd(1.5, k, hole_r=4.0, ring=True), down=[(26.0, 25.0)] if k == 3 else []) for k in range(4)]
    assert [a.state for a in run(frames).activities] == ["normal"]


def test_person_down_staying_in_a_pit_is_an_incident():
    frames = [frame(k, crowd(1.5, k, hole_r=4.0, ring=True), down=[(26.0 + 0.2 * (k % 2), 25.0)] if k >= 1 else [])
              for k in range(4)]
    assert [a.state for a in run(frames).activities] == ["incident"]


def test_fight_is_a_new_small_hole_with_people_in_it():
    fighters = [(24.6, 25.0), (25.4, 25.1)]
    frames = [frame(0, crowd(1.5, 0)), frame(1, crowd(1.5, 1)),
              frame(2, crowd(1.5, 2, hole_r=1.6) + fighters), frame(3, crowd(1.5, 3, hole_r=1.6) + fighters),
              frame(4, crowd(1.5, 4, hole_r=1.6) + fighters)]
    assert run(frames).candidates == []          # fights are off by default (not tuned)
    out = run(frames, fights=True)
    assert [c.type for c in out.candidates] == [IncidentType.FIGHT]
    assert math.dist(out.candidates[0].ground, C) < 1.0
    assert out.activities == []


def test_an_old_small_hole_is_not_a_fight():
    """The same gap on every image of the window (a pillar, a tent pole): nothing new."""
    fighters = [(24.6, 25.0), (25.4, 25.1)]
    frames = [frame(k, crowd(1.5, k, hole_r=1.6) + fighters) for k in range(4)]
    assert run(frames).candidates == []


def test_a_gap_on_one_image_only_is_not_a_fight():
    fighters = [(24.6, 25.0), (25.4, 25.1)]
    frames = [frame(0, crowd(1.5, 0)), frame(1, crowd(1.5, 1)), frame(2, crowd(1.5, 2, hole_r=1.6) + fighters)]
    assert run(frames).candidates == []


def test_still_person_inside_a_pit_is_an_incident_without_person_down():
    """The detector gives no person_down from above: someone who stays put inside the pit."""
    frames = [frame(k, crowd(1.5, k, hole_r=4.0, ring=True) + [(26.0 + 0.1 * (k % 2), 25.0)]) for k in range(4)]
    assert [a.state for a in run(frames, still_inside=True).activities] == ["incident"]
    assert [a.state for a in run(frames).activities] == ["normal"]   # off by default: false incidents on v3


def test_small_empty_hole_is_not_a_fight():
    frames = [frame(0, crowd(1.5, 0)), frame(1, crowd(1.5, 1, hole_r=1.6))]
    assert run(frames).candidates == []


def test_thresholds_follow_the_crowd_density():
    for d in (1.0, 2.5):
        frames = [frame(k, crowd(d, k, hole_r=4.0, ring=True)) for k in range(3)]
        assert [a.state for a in run(frames).activities] == ["normal"], d


def test_sparse_crowd_has_no_holes():
    """Below crowd_min the spaces between people are not holes."""
    frames = [frame(k, crowd(0.25, k)) for k in range(3)]
    out = run(frames)
    assert out.activities == [] and out.candidates == []


def test_two_metre_cells_still_find_a_pit():
    frames = [frame(k, crowd(1.5, k, hole_r=4.5, ring=True)) for k in range(3)]
    assert [a.state for a in run(frames, cell_m=2.0, sigma_m=1.0).activities] == ["normal"]
