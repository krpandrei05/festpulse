"""Evaluation harness: analyzer vs. rule twin (architecture §12, ticket S5)."""

import math
from pathlib import Path

import pytest

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.data.synth_windows import WindowNoise
from festpulse_ml.eval.analyzers import (Alarm, Detection, EvalConfig, GroundTruth, alarms_from,
                                         evaluate, score)
from festpulse_ml.registry import load
from synth_writer import write_dataset

SAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "dataset-sample"
CFG = EvalConfig()


def det(t, kind="fallen_person", where=(0.0, 0.0), ids=(1,), ep="e1", cam="c0"):
    return Detection(episode_id=ep, sensor_id=cam, t=t, type=kind, ground=where, track_ids=ids)


# --- alarms: the central's raising rule on one sensor ---------------------------------------

def test_a_run_of_candidates_raises_one_alarm_once_it_has_lasted_persist_s():
    dets = [det(t) for t in (3.0, 3.5, 4.0, 4.5, 5.0)]

    (a,) = alarms_from(dets, CFG)

    assert a.t_raised == pytest.approx(4.0)          # 1 s after the first candidate
    assert (a.t_first, a.t_last) == (3.0, 5.0)


def test_a_single_candidate_or_a_short_blip_raises_nothing():
    assert alarms_from([det(3.0)], CFG) == []
    assert alarms_from([det(3.0), det(3.5)], CFG) == []


def test_a_gap_longer_than_max_gap_breaks_a_run_before_it_raises():
    dets = [det(t) for t in (1.0, 1.5)] + [det(t) for t in (6.0, 6.5, 7.0)]
    assert [a.t_raised for a in alarms_from(dets, CFG)] == [7.0]


def test_a_repeat_at_the_same_spot_attaches_to_the_open_alarm():
    dets = [det(t) for t in (1.0, 1.5, 2.0)] + [det(t, where=(3.0, 0.0)) for t in (30.0, 30.5, 31.0)]

    (a,) = alarms_from(dets, CFG)

    assert (a.t_raised, a.t_last) == (2.0, 31.0)


def test_a_repeat_elsewhere_is_a_new_alarm():
    dets = [det(t) for t in (1.0, 1.5, 2.0)] + [det(t, where=(9.0, 0.0)) for t in (30.0, 30.5, 31.0)]
    assert [a.t_raised for a in alarms_from(dets, CFG)] == [2.0, 31.0]


def test_intrusion_needs_two_seconds_like_the_central():
    short = [det(t, kind="intrusion") for t in (1.0, 1.5, 2.0, 2.5)]
    assert alarms_from(short, CFG) == []
    assert [a.t_raised for a in alarms_from(short + [det(3.0, kind="intrusion")], CFG)] == [3.0]


def test_candidates_far_apart_or_of_other_types_are_separate_runs():
    near = [det(t, where=(0.0, 0.0)) for t in (1.0, 1.5, 2.0)]
    far = [det(t, where=(20.0, 0.0), ids=(2,)) for t in (1.0, 1.5, 2.0)]
    fight = [det(t, kind="fight", ids=(5, 6)) for t in (1.0, 1.5, 2.0)]
    assert len(alarms_from(near + far + fight, CFG)) == 3


def test_sensors_and_episodes_never_share_a_run():
    dets = [det(1.0), det(1.5, cam="c1"), det(2.0, ep="e2")]
    assert alarms_from(dets, CFG) == []


# --- scoring ---------------------------------------------------------------------------------

def gt(kind="fallen_person", t0=5.0, t1=20.0, ids=(1,), center=None, radius=None, ep="e1",
       cam="c0"):
    return GroundTruth(episode_id=ep, sensor_id=cam, type=kind, t_start=t0, t_end=t1,
                       person_ids=ids, center=center, radius_m=radius)


def alarm(t, kind="fallen_person", where=(0.0, 0.0), ids=(1,), ep="e1", cam="c0"):
    return Alarm(episode_id=ep, sensor_id=cam, type=kind, t_first=t - 1, t_raised=t, t_last=t + 5,
                 ground=where, track_ids=ids)


def test_an_alarm_on_the_event_person_during_the_event_is_a_detection():
    s = score([alarm(10.0)], [gt()], hours={("e1", "c0"): 0.01}, normal_moshpit_hours={},
              cfg=CFG)["fallen_person"]

    assert (s.events, s.detected, s.alarms, s.true_alarms) == (1, 1, 1, 1)
    assert s.recall == 1.0 and s.precision == 1.0
    assert s.time_to_detect_s == [5.0]
    assert s.false_alarms_per_h == 0.0


def test_an_alarm_before_the_event_or_on_someone_else_is_false():
    alarms = [alarm(2.0), alarm(10.0, ids=(9,), where=(30.0, 0.0))]

    s = score(alarms, [gt()], hours={("e1", "c0"): 0.5}, normal_moshpit_hours={}, cfg=CFG)["fallen_person"]

    assert (s.detected, s.true_alarms, s.alarms) == (0, 0, 2)
    assert s.recall == 0.0 and s.false_alarms_per_h == pytest.approx(4.0)


def test_an_alarm_shortly_after_the_event_ends_still_counts_within_grace():
    s = score([alarm(22.0)], [gt(t1=20.0)], {("e1", "c0"): 0.01}, {}, CFG)["fallen_person"]
    assert s.detected == 1


def test_location_matches_when_track_ids_differ():
    a = alarm(10.0, kind="moshpit_incident", where=(1.0, 1.0), ids=())
    g = gt(kind="moshpit_incident", ids=(), center=(0.0, 0.0), radius=4.0)
    assert score([a], [g], {("e1", "c0"): 0.01}, {}, CFG)["moshpit_incident"].detected == 1


def test_flight_from_a_point_is_scored_as_fight():
    a = alarm(10.0, kind="fight", ids=(3,))
    g = gt(kind="flight_from_point", ids=(3, 4))
    assert score([a], [g], {("e1", "c0"): 0.01}, {}, CFG)["fight"].detected == 1


def test_false_alarms_on_normal_moshpits_are_reported_apart():
    alarms = [alarm(10.0, kind="fight", ids=(7, 8))]

    s = score(alarms, [], hours={("e1", "c0"): 0.25}, normal_moshpit_hours={("e1", "c0"): 0.25},
              cfg=CFG)["fight"]

    assert s.false_alarms_per_h == pytest.approx(4.0)
    assert s.false_alarms_per_h_normal_moshpit == pytest.approx(4.0)


def test_false_alarms_elsewhere_do_not_count_against_normal_moshpits():
    alarms = [alarm(10.0, kind="fight", ids=(7, 8), ep="calm")]

    s = score(alarms, [], hours={("calm", "c0"): 0.25, ("pit", "c0"): 0.25},
              normal_moshpit_hours={("pit", "c0"): 0.25}, cfg=CFG)["fight"]

    assert s.false_alarms_per_h == pytest.approx(2.0)
    assert s.false_alarms_per_h_normal_moshpit == 0.0


def test_types_without_events_or_alarms_still_get_a_row():
    rows = score([], [], {("e1", "c0"): 1.0}, {}, CFG)
    assert set(rows) >= {"fallen_person", "fight", "moshpit_incident"}
    assert rows["fight"].recall is None and rows["fight"].false_alarms_per_h == 0.0


# --- end to end on written datasets ----------------------------------------------------------

def falls(x, y, t_fall):
    return lambda t: (x, y, "down") if t >= t_fall else (x - 1.0 * (t_fall - t), y, "upright")


def standing(x, y):
    return lambda t: (x, y, "upright")


def circling(r, a0, speed=2.0):
    return lambda t: (r * math.cos(a0 + speed / r * t), r * math.sin(a0 + speed / r * t), "upright")


@pytest.fixture
def ds(tmp_path):
    crowd = {100 + i: standing(10.0 + i, 5.0) for i in range(5)}
    pit = {200 + i: circling(5.0, 2 * math.pi * i / 12) for i in range(12)}
    return SynthDataset(write_dataset(tmp_path / "d", {
        "fall": ({1: falls(0.0, 0.0, 5.0), **crowd},
                 [{"type": "fallen_person", "t_start": 5.0, "t_end": 20.0, "person_ids": [1]}]),
        "calm": (crowd, []),
        "pit": (pit, [{"type": "moshpit_normal", "t_start": 0.0, "t_end": 20.0,
                       "center": [0.0, 0.0], "radius_m": 6.0, "person_ids": list(pit)}]),
    }))


def test_lying_persistence_finds_the_fall_after_its_threshold_and_nothing_else(ds):
    report = evaluate(ds, load("lying-persistence@1"), CFG)

    s = report["fallen_person"]
    assert (s.events, s.detected, s.alarms) == (1, 1, 1)
    assert 5.0 <= s.time_to_detect_s[0] <= 7.5               # 5 s down + 1 s persistence (+ 2 Hz)
    assert s.false_alarms_per_h == 0.0


def test_no_alarm_on_the_normal_moshpit(ds):
    for ref in ("asym-motion@1", "cyclic-motion@1", "lying-persistence@1"):
        report = evaluate(ds, load(ref), CFG)
        assert all(s.false_alarms_per_h_normal_moshpit == 0.0 for s in report.values()), ref


def test_hours_are_observed_time_and_normal_moshpit_hours_only_those_episodes(ds):
    report = evaluate(ds, load("lying-persistence@1"), CFG)
    s = report["fallen_person"]
    assert s.hours == pytest.approx(3 * (19.9 - 10.0) / 3600, rel=0.05)   # windows from 10 s on
    assert s.normal_moshpit_hours == pytest.approx((19.9 - 10.0) / 3600, rel=0.05)


def test_the_sample_runs_end_to_end_with_no_events():
    report = evaluate(SynthDataset(SAMPLE), load("lying-persistence@1"),
                      EvalConfig(window_s=2.0, noise=WindowNoise()))
    assert report["fallen_person"].events == 0 and report["fallen_person"].alarms == 0


def test_an_event_the_camera_never_sees_is_not_counted(tmp_path):
    d = SynthDataset(write_dataset(tmp_path / "d", {"e": ({1: standing(0.0, 0.0)}, [
        {"type": "fallen_person", "t_start": 5.0, "t_end": 20.0, "person_ids": [99]}])}))
    assert evaluate(d, load("lying-persistence@1"), CFG)["fallen_person"].events == 0
