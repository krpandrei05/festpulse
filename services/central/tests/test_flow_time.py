"""What happens with time and team positions: arrival, reminders, quiet period, clearing."""

import pytest

from helpers import command, confirmed_incident, feed, make_flow, move_team, ms, raise_incident

NEAR_PIT = (306.0, 188.2)  # 6.4 m away
FAR = (250.0, 120.0)


def dispatched(flow):
    inc = confirmed_incident(flow).incident_id
    command(flow, 3.0, "dispatch", inc, team_id="medic-2")
    return inc


def test_central_marks_an_acknowledged_team_on_scene_within_10_m():
    flow = make_flow()
    inc = dispatched(flow)
    command(flow, 4.0, "ack", inc, role="medic", team="medic-2")

    assert move_team(flow, 5.0, FAR).incidents == []
    [incident] = move_team(flow, 6.0, NEAR_PIT).incidents

    assert incident.state == "on_scene"
    assert incident.timeline[-1].actor.role == "system"
    assert move_team(flow, 7.0, NEAR_PIT).incidents == []


def test_a_team_that_has_not_acknowledged_is_not_marked_on_scene():
    flow = make_flow()
    dispatched(flow)

    assert move_team(flow, 5.0, NEAR_PIT).incidents == []


def reminders(flow, t_s):
    return [(a.role, a.kind) for a in flow.tick(ms(t_s)).alerts]


def test_control_is_reminded_every_60_s_until_it_confirms_or_dismisses():
    flow = make_flow()
    inc = raise_incident(flow).incident_id  # raised at t = 1

    assert reminders(flow, 60.0) == []
    assert reminders(flow, 61.0) == [("control", "reminder")]
    assert reminders(flow, 90.0) == []
    assert reminders(flow, 121.0) == [("control", "reminder")]
    command(flow, 130.0, "confirm", inc)
    assert reminders(flow, 300.0) == []


def test_control_is_reminded_while_a_dispatched_team_has_not_acknowledged():
    flow = make_flow()
    inc = dispatched(flow)  # dispatched at t = 3

    assert reminders(flow, 62.0) == []
    assert reminders(flow, 63.0) == [("control", "reminder")]
    command(flow, 70.0, "ack", inc, role="medic", team="medic-2")
    assert reminders(flow, 200.0) == []


@pytest.mark.parametrize("close", ["dismiss", "resolve"])
def test_a_closed_incident_keeps_its_spot_quiet_for_60_s(close):
    flow = make_flow()
    first = raise_incident(flow)
    if close == "resolve":
        command(flow, 2.0, "confirm", first.incident_id)
    command(flow, 3.0, close, first.incident_id)

    for t in (4.0, 4.5, 5.0, 62.0, 62.5):
        out = feed(flow, t, sensor="cam-pole-2")
        assert out.incidents == [] and out.alerts == []
    # another type, or another spot, is not affected
    assert raise_incident(flow, 10.0, type="fight").type == "fight"
    assert raise_incident(flow, 20.0, ground=(330.0, 188.2)).state == "detected"

    second = raise_incident(flow, 63.0, sensor="cam-pole-2")
    assert second.incident_id != first.incident_id


def test_a_closed_incident_is_cleared_after_10_minutes():
    flow = make_flow()
    inc = raise_incident(flow).incident_id
    command(flow, 2.0, "dismiss", inc)

    assert flow.tick(ms(601.0)).cleared == []
    assert flow.tick(ms(602.0)).cleared == [("main-front", inc)]
    assert flow.tick(ms(603.0)).cleared == []
    [(_, rejection)] = command(flow, 604.0, "confirm", inc).errors
    assert rejection.error.startswith("unknown_incident")
