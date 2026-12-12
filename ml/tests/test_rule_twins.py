import math
import time
from dataclasses import replace

import numpy as np
import pytest

from fp_contracts.ml import AnalysisOut, IncidentType
from festpulse_ml.rules.asym_motion import AsymMotion
from festpulse_ml.rules.cyclic_motion import CyclicMotion
from festpulse_ml.rules.lying_persistence import LyingPersistence
from windows import (bouncing, circling, falls_at, fighting, fleeing, make_window, standing,
                     walking)


def bystanders(n=8, x0=20.0):
    return {100 + i: standing(x0 + 1.5 * (i % 4), 1.5 * (i // 4)) for i in range(n)}


def pit(n=12, cx=0.0, cy=0.0, r=5.0):
    return {200 + i: circling(cx, cy, r, 2 * math.pi * i / n) for i in range(n)}


def by_type(out: AnalysisOut, kind: IncidentType):
    return [c for c in out.candidates if c.type == kind]


# --- lying-persistence@1 (fallen person) ---------------------------------------------------

def test_a_person_down_and_still_for_long_enough_is_a_fallen_person_candidate():
    w = make_window({1: falls_at(10.0, 5.0, t_fall=2.0), **bystanders()}, duration_s=10.0)

    out = LyingPersistence().analyze(w, None)

    (c,) = out.candidates
    assert c.type == IncidentType.FALLEN_PERSON and c.track_ids == (1,)
    assert c.ground == pytest.approx((10.0, 5.0), abs=0.01)
    assert c.evidence["down_for_s"] == pytest.approx(8.0, abs=0.3)
    assert 0.0 < c.conf <= 1.0


def test_down_for_less_than_the_threshold_is_not_a_candidate():
    w = make_window({1: falls_at(10.0, 5.0, t_fall=7.0)}, duration_s=10.0)
    assert LyingPersistence().analyze(w, None).candidates == []


def test_a_down_track_that_keeps_moving_is_not_lying():
    w = make_window({1: lambda t: (t * 0.6, 0.0, "person_down")}, duration_s=10.0)
    assert LyingPersistence().analyze(w, None).candidates == []


def test_a_track_lost_seconds_ago_raises_nothing():
    lost = lambda t: (5.0, 5.0, "person_down") if t < 6.0 else None
    w = make_window({1: lost}, duration_s=10.0)
    assert LyingPersistence().analyze(w, None).candidates == []


def test_works_at_low_frame_rate_with_dropped_frames():
    w = make_window({1: falls_at(10.0, 5.0, t_fall=2.0)}, duration_s=10.0, fps=2.0, drop=0.3, seed=3)
    assert len(LyingPersistence().analyze(w, None).candidates) == 1


def test_motion_around_the_fallen_person_is_reported():
    w = make_window({1: standing(0.0, 0.0, "person_down"), **pit(r=2.5)}, duration_s=10.0)
    (c,) = LyingPersistence().analyze(w, None).candidates
    assert c.evidence["motion_around"] > 1.0


# --- asym-motion@1 (fight, flight from a point) --------------------------------------------

def test_two_people_fighting_among_calm_bystanders_is_a_fight():
    w = make_window({1: fighting(0.0, 0.0, 0.0), 2: fighting(0.8, 0.3, 1.0), **bystanders(x0=3.0)},
                    duration_s=4.0)

    (c,) = AsymMotion().analyze(w, None).candidates

    assert c.type == IncidentType.FIGHT and set(c.track_ids) == {1, 2}
    assert c.ground == pytest.approx((0.4, 0.15), abs=0.6)


def test_a_moshpit_is_not_a_fight():
    w = make_window({**pit(), **{300 + i: bouncing(15.0, 0.0, i) for i in range(8)}}, duration_s=4.0)
    assert AsymMotion().analyze(w, None).candidates == []


def test_people_walking_past_are_not_a_fight():
    w = make_window({i: walking(0.0, 1.0 * i, 1.4, 0.0) for i in range(6)}, duration_s=4.0)
    assert AsymMotion().analyze(w, None).candidates == []


def test_people_running_away_from_one_point_is_flight():
    runners = {i: fleeing(5.0, 5.0, 2 * math.pi * i / 6, t_start=1.0) for i in range(6)}
    w = make_window({**runners, **bystanders()}, duration_s=4.0)

    (c,) = AsymMotion().analyze(w, None).candidates

    assert c.type == IncidentType.FIGHT and c.evidence["flight"] == 1.0
    assert c.ground == pytest.approx((5.0, 5.0), abs=1.5)
    assert len(c.track_ids) == 6


def test_a_crowd_running_the_same_way_is_not_flight():
    w = make_window({i: walking(0.0, 1.0 * i, 3.0, 0.5) for i in range(8)}, duration_s=4.0)
    assert AsymMotion().analyze(w, None).candidates == []


# --- cyclic-motion@1 (moshpit normal vs. incident) -----------------------------------------

def test_a_circle_pit_is_a_normal_moshpit():
    w = make_window({**pit(cx=30.0, cy=10.0), **bystanders()}, duration_s=10.0)

    out = CyclicMotion().analyze(w, None)

    assert out.candidates == []
    (a,) = out.activities
    assert (a.kind, a.state) == ("moshpit", "normal")
    assert a.center == pytest.approx((30.0, 10.0), abs=1.0)
    assert 4.0 <= a.radius_m <= 8.0


def test_radial_in_and_out_moshing_is_a_normal_moshpit():
    w = make_window({300 + i: bouncing(0.0, 0.0, 2 * math.pi * i / 10) for i in range(10)},
                    duration_s=10.0)
    (a,) = CyclicMotion().analyze(w, None).activities
    assert a.state == "normal"


def test_a_person_down_inside_the_pit_makes_it_an_incident():
    w = make_window({**pit(), 1: standing(0.5, 0.0, "person_down")}, duration_s=10.0)
    (a,) = CyclicMotion().analyze(w, None).activities
    assert a.state == "incident"


def test_flight_from_a_point_inside_the_pit_makes_it_an_incident():
    runners = {400 + i: fleeing(0.0, 0.0, 2 * math.pi * i / 6 + 0.3, t_start=7.0, speed=3.5)
               for i in range(6)}
    w = make_window({**pit(), **runners}, duration_s=10.0)
    (a,) = CyclicMotion().analyze(w, None).activities
    assert a.state == "incident"


def test_calm_or_walking_crowds_have_no_moshpit():
    calm = {**bystanders(16), **{i: walking(0.0, 1.0 * i, 1.4, 0.0) for i in range(6)}}
    assert CyclicMotion().analyze(make_window(calm, duration_s=10.0), None).activities == []


# --- shared rules for every analyzer (architecture §12) ------------------------------------

ANALYZERS = [LyingPersistence, AsymMotion, CyclicMotion]


@pytest.mark.parametrize("cls", ANALYZERS)
def test_identity_and_protocol_fields(cls):
    a = cls()
    assert a.method == "rule" and a.version == "1" and a.window_s > 0
    assert isinstance(a.incident_types, tuple)


@pytest.mark.parametrize("cls", ANALYZERS)
def test_empty_window_and_tracks_without_ground_give_nothing(cls):
    empty = make_window({}, duration_s=2.0)
    no_ground = make_window({1: standing(0, 0, "person_down")}, duration_s=10.0)
    no_ground = replace(no_ground, frames=[
        replace(f, tracks=[replace(o, ground=None) for o in f.tracks]) for f in no_ground.frames])
    for w in (empty, no_ground):
        out = cls().analyze(w, None)
        assert out.candidates == [] and out.activities == []


@pytest.mark.parametrize("cls", ANALYZERS)
def test_same_input_same_output(cls):
    w = make_window({**pit(), 1: standing(0.5, 0.0, "person_down"), 2: fighting(20, 0, 0),
                     3: fighting(20.7, 0.2, 1)}, duration_s=10.0, drop=0.2)
    a = cls()
    assert a.analyze(w, None) == a.analyze(w, None)


@pytest.mark.parametrize("cls", ANALYZERS)
def test_under_50_ms_for_a_busy_window(cls):
    tracks = {i: circling(10.0 * (i // 30), 0.0, 3.0 + (i % 30) / 10, i) for i in range(300)}
    w = make_window(tracks, duration_s=cls().window_s)
    a = cls()
    a.analyze(w, None)
    t0 = time.perf_counter()
    for _ in range(5):
        a.analyze(w, None)
    assert (time.perf_counter() - t0) / 5 < 0.050


def _with_lying_keypoints(w):
    """Every observation boxed as `person` but with a horizontal torso in its keypoints."""
    kp = np.zeros((17, 3))
    kp[[5, 6], :] = [[100, 50, 0.9], [100, 60, 0.9]]      # shoulders
    kp[[11, 12], :] = [[160, 50, 0.9], [160, 60, 0.9]]    # hips, level with the shoulders
    frames = [replace(f, tracks=[replace(o, box=replace(o.box, cls="person"), keypoints=kp)
                                 for o in f.tracks]) for f in w.frames]
    return replace(w, frames=frames)


def test_keypoints_mark_a_person_down_from_a_close_camera_only():
    close = _with_lying_keypoints(make_window({1: standing(3.0, 3.0)}, 10.0, camera_height_m=6.0))
    drone = _with_lying_keypoints(make_window({1: standing(3.0, 3.0)}, 10.0, camera_height_m=65.0))

    assert len(LyingPersistence().analyze(close, None).candidates) == 1
    assert LyingPersistence().analyze(drone, None).candidates == []
