import time

import numpy as np
import pytest

from fp_contracts.ml import GroundGrid, IncidentType
from festpulse_ml.registry import load
from windows import T0, circling, make_window, standing, walking

# --- intrusion-polygon@1 (restricted areas) ------------------------------------------------

BACKSTAGE = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]


def intrusion(areas=(BACKSTAGE,), **params):
    return load("intrusion-polygon@1", areas=areas, **params)


def test_only_the_track_inside_a_restricted_area_is_an_intrusion():
    w = make_window({1: standing(3.0, 4.0), 2: standing(14.0, 4.0)}, duration_s=2.0)

    (c,) = intrusion().analyze(w, None).candidates

    assert c.type == IncidentType.INTRUSION and c.track_ids == (1,)
    assert c.ground == pytest.approx((3.0, 4.0))
    assert c.sigma_m == pytest.approx(0.8) and c.conf == pytest.approx(0.8)


def test_a_track_that_left_the_picture_is_no_longer_an_intrusion():
    seen_until = lambda last: lambda t: (3.0, 4.0, "person") if t <= last else None
    w = make_window({1: seen_until(2.0), 2: seen_until(0.2)}, duration_s=2.0)

    (c,) = intrusion().analyze(w, None).candidates

    assert c.track_ids == (1,)


def test_the_candidate_says_which_area_was_entered():
    l_shape = [(20.0, 0.0), (30.0, 0.0), (30.0, 4.0), (24.0, 4.0), (24.0, 10.0), (20.0, 10.0)]
    w = make_window({1: standing(28.0, 2.0), 2: standing(28.0, 8.0)}, duration_s=2.0)

    (c,) = intrusion(areas=(BACKSTAGE, l_shape)).analyze(w, None).candidates

    assert c.track_ids == (1,)                  # track 2 stands in the notch of the L
    assert c.evidence == {"area": 1.0}


# --- density-threshold@1 (critical density) ------------------------------------------------

ORIGIN = (100.0, 200.0)


def crowd(value: float, rows=slice(2, 4), cols=slice(6, 8)) -> np.ndarray:
    """An empty 8 x 10 map (2 m cells) with one block of the given density."""
    d = np.zeros((8, 10), dtype=np.float32)
    d[rows, cols] = value
    return d


def history(*maps: np.ndarray, velocity: np.ndarray | None = None) -> list[GroundGrid]:
    """One grid per second, oldest first, as central builds them."""
    return [GroundGrid(zone_id="main-front", ts=T0 + i, origin=ORIGIN, cell_m=2.0,
                       density=d, velocity=velocity) for i, d in enumerate(maps)]


def density(**params):
    return load("density-threshold@1", **params)


def test_four_people_per_square_metre_is_attention_at_the_centre_of_the_crowd():
    (c,) = density().analyze(history(crowd(4.0)), None)

    assert c.type == IncidentType.CRITICAL_DENSITY and c.track_ids == ()
    assert c.evidence["level"] == 2.0
    # columns 6-7 are x, rows 2-3 are y: 2 m cells from the origin
    assert c.ground == pytest.approx((100.0 + 14.0, 200.0 + 6.0))
    assert c.evidence["peak_density"] == pytest.approx(4.0)
    assert c.evidence["area_m2"] == pytest.approx(16.0)


def test_less_than_the_attention_threshold_raises_nothing():
    assert density().analyze(history(crowd(3.9)), None) == []


def level_of(maps, **params) -> float:
    (c,) = density(**params).analyze(history(*maps), None)
    return c.evidence["level"]


def test_five_people_per_square_metre_for_ten_seconds_is_critical():
    (c,) = density().analyze(history(*[crowd(5.0)] * 11), None)

    assert c.evidence["level"] == 3.0
    assert c.evidence["sustained_s"] == pytest.approx(10.0)


def test_five_people_per_square_metre_for_less_than_ten_seconds_is_still_attention():
    assert level_of([crowd(5.0)] * 10) == 2.0


def test_dropping_below_the_critical_density_restarts_the_clock():
    assert level_of([crowd(5.0)] * 8 + [crowd(4.5)] + [crowd(5.0)] * 8) == 2.0


def test_a_cell_unobserved_for_up_to_three_seconds_keeps_the_clock_running():
    assert level_of([crowd(5.0)] * 5 + [crowd(np.nan)] * 2 + [crowd(5.0)] * 4) == 3.0
    assert level_of([crowd(5.0)] * 5 + [crowd(np.nan)] * 4 + [crowd(5.0)] * 4) == 2.0


def test_missing_maps_count_as_unobserved():
    grids = history(*[crowd(5.0)] * 11)
    assert density().analyze(grids[:5] + grids[7:], None)[0].evidence["level"] == 3.0
    assert density().analyze(grids[:5] + grids[9:], None)[0].evidence["level"] == 2.0


def flow(vx: float = 0.0, vy: float = 0.0) -> np.ndarray:
    v = np.zeros((8, 10, 2), dtype=np.float32)
    v[..., 0], v[..., 1] = vx, vy
    return v


def counter_flow(speed: float = 0.8) -> np.ndarray:
    """The two columns of the crowd() block walk against each other."""
    v = flow(vx=speed)
    v[:, 7:, 0] = -speed
    return v


def only_level(velocity, value=4.0) -> float:
    (c,) = density().analyze(history(*[crowd(value)] * 4, velocity=velocity), None)
    return c.evidence["level"]


def test_counter_flow_held_for_three_seconds_in_a_dense_crowd_is_critical():
    assert density().analyze(history(*[crowd(4.0)] * 3, velocity=counter_flow()), None)[0].evidence["level"] == 2.0
    (c,) = density().analyze(history(*[crowd(4.0)] * 4, velocity=counter_flow()), None)

    assert c.evidence["level"] == 3.0 and c.evidence["turbulence"] == 1.0


def test_a_dense_crowd_moving_one_way_is_not_turbulent():
    assert only_level(flow(vx=0.8)) == 2.0


def test_shuffling_on_the_spot_is_too_slow_to_be_turbulence():
    assert only_level(counter_flow(speed=0.2)) == 2.0


def test_two_moving_cells_are_too_few_to_call_it_turbulence():
    v = flow()
    v[2, 6], v[2, 7] = (0.8, 0.0), (-0.8, 0.0)
    assert only_level(v) == 2.0


def test_unknown_velocity_is_not_turbulence():
    assert only_level(None) == 2.0
    assert only_level(flow(np.nan, np.nan)) == 2.0


def test_sparse_neighbours_do_not_decide_turbulence():
    d = crowd(4.0, cols=slice(6, 7)) + crowd(1.0, cols=slice(7, 8))
    (c,) = density().analyze(history(*[d] * 4, velocity=counter_flow()), None)
    assert c.evidence["level"] == 2.0


# --- where a critical crowd is -------------------------------------------------------------

def test_a_critical_corner_is_reported_where_it_is_not_at_the_centre_of_the_region():
    d = np.full((30, 30), 4.2, dtype=np.float32)
    d[0:3, 0:3] = 5.5

    (c,) = density().analyze(history(*[d] * 11), None)

    assert c.evidence["level"] == 3.0 and c.evidence["peak_density"] == pytest.approx(5.5)
    assert c.ground == pytest.approx((103.0, 203.0))


def test_counter_flow_in_a_thin_crowd_raises_nothing():
    assert density().analyze(history(crowd(3.0), velocity=counter_flow()), None) == []


@pytest.mark.parametrize("people_per_m2, level", [
    (1.9, None), (2.0, "info"), (3.9, "info"), (4.0, "attention"), (9.0, "attention"),
    (float("nan"), None)])
def test_the_map_level_of_one_reading(people_per_m2, level):
    # info only colours the map; critical needs time or motion, so only a candidate says it
    assert density().map_level(people_per_m2) == level


def test_two_crowds_apart_are_two_candidates():
    d = crowd(4.0) + crowd(6.0, rows=slice(6, 8), cols=slice(0, 1))

    near, far = sorted(density().analyze(history(d), None), key=lambda c: c.ground[1])

    assert near.evidence["peak_density"] == 4.0 and far.evidence["peak_density"] == 6.0
    assert far.ground == pytest.approx((101.0, 214.0))


def test_the_thresholds_are_parameters():
    assert level_of([crowd(3.0)], attention=3.0) == 2.0
    assert level_of([crowd(6.0)] * 4, critical=6.0, sustain_s=3.0) == 3.0
    assert only_level_with(counter_flow(), turbulence_coherence=0.0) == 2.0
    assert density(info=1.0).map_level(1.5) == "info"


def only_level_with(velocity, **params) -> float:
    (c,) = density(**params).analyze(history(*[crowd(4.0)] * 4, velocity=velocity), None)
    return c.evidence["level"]


def test_a_longer_sustain_time_asks_for_a_longer_history():
    assert density().window_s >= 10.0
    assert density(sustain_s=30.0).window_s >= 30.0


# --- shared rules for both (architecture §12) ----------------------------------------------

@pytest.mark.parametrize("ref", ["intrusion-polygon@1", "density-threshold@1"])
def test_identity_and_protocol_fields(ref):
    a = load(ref, **({"areas": [BACKSTAGE]} if ref.startswith("intrusion") else {}))
    assert a.method == "rule" and a.version == "1" and a.window_s > 0
    assert isinstance(a.incident_types, tuple)


def test_empty_input_gives_nothing():
    for w in (make_window({}, duration_s=2.0), make_window({}, duration_s=2.0, drop=1.0)):
        assert intrusion().analyze(w, None).candidates == []
    assert density().analyze([], None) == []
    assert density().analyze(history(crowd(np.nan)), None) == []


@pytest.mark.parametrize("areas", [(), ([],), ([(0.0, 0.0), (1.0, 1.0)],)])
def test_missing_or_broken_areas_are_refused(areas):
    with pytest.raises(ValueError, match="areas"):
        intrusion(areas=areas)


def test_same_input_same_output():
    w = make_window({1: standing(3.0, 4.0), 2: walking(-2.0, 5.0, 2.0, 0.0)}, duration_s=2.0)
    grids = history(*[crowd(5.0)] * 11, velocity=counter_flow())
    assert intrusion().analyze(w, None) == intrusion().analyze(w, None)
    assert density().analyze(grids, None) == density().analyze(grids, None)


def mean_seconds(call) -> float:
    call()
    t0 = time.perf_counter()
    for _ in range(5):
        call()
    return (time.perf_counter() - t0) / 5


def test_intrusion_is_under_50_ms_for_a_busy_window():
    tracks = {i: circling(10.0 * (i // 30), 0.0, 3.0 + (i % 30) / 10, i) for i in range(300)}
    w = make_window(tracks, duration_s=2.0)
    a = intrusion(areas=[BACKSTAGE] * 10)
    assert mean_seconds(lambda: a.analyze(w, None)) < 0.050


def test_density_is_under_50_ms_for_a_zone_packed_everywhere():
    # 100 x 60 m all dense and all moving one way: no early exit from the turbulence search
    packed = np.full((30, 50), 6.0, dtype=np.float32)
    one_way = np.zeros((30, 50, 2), dtype=np.float32)
    one_way[..., 0] = 0.8
    grids = history(*[packed] * 15, velocity=one_way)
    a = density()
    assert mean_seconds(lambda: a.analyze(grids, None)) < 0.050
