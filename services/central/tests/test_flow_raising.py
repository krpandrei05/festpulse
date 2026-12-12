"""Raising incidents from candidates (docs/architecture.md section 6.4)."""

import pytest

from helpers import PIT, feed, make_flow, raise_incident


def test_a_candidate_that_persists_raises_one_detected_incident():
    flow = make_flow()

    assert feed(flow, 0.0).incidents == []
    assert feed(flow, 0.5).incidents == []
    [incident] = feed(flow, 1.0).incidents

    assert (incident.type, incident.state, incident.level) == ("fallen_person", "detected", "critical")
    assert incident.raised_by == "persistence"
    assert incident.zone == "main-front"
    assert incident.location.ground == PIT
    assert [s.sensor_id for s in incident.sources] == ["cam-foh-1"]


def test_a_pause_longer_than_the_gap_restarts_the_count():
    flow = make_flow()
    feed(flow, 0.0)

    assert feed(flow, 3.0).incidents == []
    assert feed(flow, 3.5).incidents == []
    assert len(feed(flow, 4.0).incidents) == 1


def test_an_intrusion_has_to_last_two_seconds():
    flow = make_flow()
    for t in (0.0, 0.5, 1.0, 1.5):
        assert feed(flow, t, type="intrusion").incidents == []

    [incident] = feed(flow, 2.0, type="intrusion").incidents
    assert incident.level == "attention"


def test_a_candidate_near_an_open_incident_attaches_to_it():
    flow = make_flow()
    first = raise_incident(flow)

    out = feed(flow, 1.5, sensor="cam-pole-2", ground=(315.0, 189.0))

    [incident] = out.incidents
    assert incident.incident_id == first.incident_id
    assert [s.sensor_id for s in incident.sources] == ["cam-foh-1", "cam-pole-2"]


def test_a_candidate_more_than_5_m_away_is_a_different_incident():
    flow = make_flow()
    first = raise_incident(flow)

    second = raise_incident(flow, 2.0, ground=(318.0, 188.2))

    assert second.incident_id != first.incident_id


def test_repeats_from_a_known_source_publish_nothing():
    flow = make_flow()
    raise_incident(flow)

    assert feed(flow, 1.5).incidents == []
    assert feed(flow, 2.0, ground=(312.9, 188.2)).incidents == []


def test_a_move_of_more_than_a_metre_is_published():
    flow = make_flow()
    raise_incident(flow)

    [incident] = feed(flow, 1.5, ground=(314.0, 188.2)).incidents

    assert incident.location.ground == (314.0, 188.2)


def test_the_location_follows_the_most_certain_recent_source():
    flow = make_flow()
    raise_incident(flow, sigma=1.5)

    [incident] = feed(flow, 1.5, sensor="cam-pole-2", ground=(313.0, 188.2), sigma=0.4).incidents
    assert (incident.location.ground, incident.location.sigma_m) == ((313.0, 188.2), 0.4)

    # cam-pole-2 goes quiet: it stops deciding where the incident is
    [incident] = feed(flow, 6.0, ground=(314.5, 188.2), sigma=1.5).incidents
    assert incident.location.ground == (314.5, 188.2)


def test_two_sensors_close_in_space_and_time_raise_at_once():
    flow = make_flow()

    assert feed(flow, 0.0, ground=(312.4, 188.2)).incidents == []
    [incident] = feed(flow, 0.4, sensor="drone-t1-rgb", ground=(314.0, 188.2)).incidents

    assert incident.raised_by == "two_sources"
    assert [s.sensor_id for s in incident.sources] == ["cam-foh-1", "drone-t1-rgb"]


@pytest.mark.parametrize("other", [
    {"t_s": 0.4, "ground": (316.0, 188.2)},  # 3.6 m, more than max(3 m, 2 * 1.13 m)
    {"t_s": 3.4, "ground": PIT},  # more than 3 s later
    {"t_s": 0.4, "ground": PIT, "type": "fight"},
])
def test_two_sensors_that_do_not_agree_raise_nothing(other):
    flow = make_flow()
    feed(flow, 0.0)

    assert feed(flow, sensor="drone-t1-rgb", **other).incidents == []


def test_uncertain_positions_widen_the_two_source_distance():
    flow = make_flow()
    feed(flow, 0.0, sigma=2.0)

    # 4.5 m apart, within 2 * sqrt(2^2 + 2^2) = 5.66 m
    [incident] = feed(flow, 0.4, sensor="drone-t1-rgb", ground=(316.9, 188.2), sigma=2.0).incidents
    assert incident.raised_by == "two_sources"
