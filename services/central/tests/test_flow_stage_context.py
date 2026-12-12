"""Stage context never blocks an incident (DD §9.3; architecture §6.4). "Flight from a point"
has no incident type of its own: it reaches central as a fight candidate."""

import itertools

import pytest

from fp_contracts.messages import StageContext

from helpers import make_flow, ms, raise_incident

SHOWS = list(itertools.product(("normal", "elevated", "maximum"),
                               ("build_up", "drop", "off"), (None, 2.0)))


def show(readiness, phase, since_drop_s, stage="main"):
    return StageContext(v=1, ts=ms(0), stage_id=stage, position_s=60.0, energy=0.9, phase=phase,
                        since_drop_s=since_drop_s, readiness=readiness, front_zones=["main-front"],
                        forecast={"surge_to_stage": False})


@pytest.mark.parametrize("type", ["fallen_person", "fight"])
@pytest.mark.parametrize("readiness, phase, since_drop_s", SHOWS)
def test_fallen_person_and_fight_are_raised_whatever_the_show_is_doing(type, readiness, phase, since_drop_s):
    flow = make_flow()
    flow.stage_context(show(readiness, phase, since_drop_s))

    incident = raise_incident(flow, type=type)

    assert (incident.state, incident.level, incident.ts) == ("detected", "critical", ms(1.0))


def test_the_incident_carries_the_context_of_its_zones_stage():
    flow = make_flow()
    flow.stage_context(show("maximum", "drop", 14.0))
    flow.stage_context(show("normal", "off", None, stage="essence"))

    incident = raise_incident(flow)

    assert incident.context.model_dump() == {
        "stage_id": "main", "readiness": "maximum", "since_drop_s": 14.0}


def test_a_zone_without_a_stage_has_no_context():
    flow = make_flow()
    flow.stage_context(show("maximum", "drop", 14.0))

    assert raise_incident(flow, zone="gate-main").context is None
