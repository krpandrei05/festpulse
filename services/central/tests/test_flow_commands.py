"""Commands and incident states (docs/architecture.md section 7.6)."""

import pytest

from helpers import command, confirmed_incident, make_flow, raise_incident


def alerted(out):
    return [(a.role, a.zone, a.kind) for a in out.alerts]


def test_control_confirms_a_detected_incident():
    flow = make_flow()
    incident = raise_incident(flow)

    [confirmed] = command(flow, 2.0, "confirm", incident.incident_id).incidents

    assert confirmed.state == "confirmed"
    assert [(t.state, t.actor.role, t.actor.user) for t in confirmed.timeline] == [
        ("detected", "system", None), ("confirmed", "control", "op-1")]


def test_field_roles_are_alerted_only_at_confirmation():
    flow = make_flow()
    incident = raise_incident(flow, type="critical_density", sensor="fusion", evidence={"level": 3.0})

    out = command(flow, 2.0, "confirm", incident.incident_id)

    assert alerted(out) == [(role, "main-front", "new") for role in
                            ("steward", "security", "stage_manager", "announcer", "staff")]


@pytest.mark.parametrize("cmd, role, team, args, error", [
    ("confirm", "medic", "medic-2", {}, "forbidden"),
    ("dispatch", "control", None, {"team_id": "medic-2"}, "invalid_state"),
    ("resolve", "control", None, {}, "invalid_state"),
])
def test_a_command_that_is_not_allowed_is_rejected_and_changes_nothing(cmd, role, team, args, error):
    flow = make_flow()
    incident = raise_incident(flow)

    out = command(flow, 2.0, cmd, incident.incident_id, role=role, team=team, **args)

    assert out.incidents == [] and out.alerts == []
    [(client_id, rejection)] = out.errors
    assert client_id == f"{role}-app"
    assert rejection.request_id == f"req-{cmd}-2.0"
    assert rejection.error.startswith(error)


def test_a_command_for_an_unknown_incident_is_rejected():
    flow = make_flow()

    [(_, rejection)] = command(flow, 2.0, "confirm", "inc-nope").errors

    assert rejection.error.startswith("unknown_incident")


def test_a_team_goes_from_dispatch_to_resolved():
    flow = make_flow()
    incident = confirmed_incident(flow)
    inc = incident.incident_id

    out = command(flow, 3.0, "dispatch", inc, team_id="medic-2")
    assert out.incidents[0].state == "dispatched"
    assert [(a.team_id, a.state) for a in out.incidents[0].assignments] == [("medic-2", "dispatched")]
    assert alerted(out) == [("medic", "main-front", "new")]

    states = []
    for t, cmd in enumerate(("ack", "en_route", "on_scene", "resolve"), start=4):
        out = command(flow, t, cmd, inc, role="medic", team="medic-2")
        states.append((out.incidents[0].state, out.incidents[0].assignments[0].state))
    assert states == [(s, s) for s in ("acknowledged", "en_route", "on_scene", "resolved")]
    assert [t.state for t in out.incidents[0].timeline] == [
        "detected", "confirmed", "dispatched", "acknowledged", "en_route", "on_scene", "resolved"]


@pytest.mark.parametrize("cmd, team, args, error", [
    ("en_route", "medic-2", {}, "invalid_state"),  # before ack
    ("resolve", "medic-2", {}, "invalid_state"),  # a team resolves only on scene
    ("ack", "medic-1", {}, "forbidden"),  # not dispatched to this incident
])
def test_a_team_follows_its_assignment_step_by_step(cmd, team, args, error):
    flow = make_flow()
    inc = confirmed_incident(flow).incident_id
    command(flow, 3.0, "dispatch", inc, team_id="medic-2")

    [(_, rejection)] = command(flow, 4.0, cmd, inc, role="medic", team=team, **args).errors

    assert rejection.error.startswith(error)


@pytest.mark.parametrize("args, error", [
    ({"team_id": "medic-9"}, "unknown_team"),
    ({"team_id": "medic-2"}, "invalid_state"),  # already assigned
    ({}, "bad_args"),
])
def test_dispatch_checks_the_team(args, error):
    flow = make_flow()
    inc = confirmed_incident(flow).incident_id
    command(flow, 3.0, "dispatch", inc, team_id="medic-2")

    [(_, rejection)] = command(flow, 4.0, "dispatch", inc, **args).errors

    assert rejection.error.startswith(error)


def test_the_incident_follows_its_first_team():
    flow = make_flow()
    inc = confirmed_incident(flow).incident_id
    command(flow, 3.0, "dispatch", inc, team_id="medic-2")
    command(flow, 4.0, "dispatch", inc, team_id="security-1")

    [incident] = command(flow, 5.0, "ack", inc, role="security", team="security-1").incidents

    assert incident.state == "dispatched"
    assert [(a.team_id, a.state) for a in incident.assignments] == [
        ("medic-2", "dispatched"), ("security-1", "acknowledged")]


def test_a_team_from_another_zone_is_alerted_on_its_own_zone_topic():
    flow = make_flow()
    inc = confirmed_incident(flow).incident_id

    out = command(flow, 3.0, "dispatch", inc, team_id="medic-1")  # covers main-golden and gate-main

    assert alerted(out) == [("medic", "main-golden", "new")]


@pytest.mark.parametrize("cmd, args, state", [
    ("resolve", {}, "resolved"),
    ("handover", {"to": "smurd"}, "handed_over"),
])
def test_control_closes_any_confirmed_incident(cmd, args, state):
    flow = make_flow()
    inc = confirmed_incident(flow).incident_id
    command(flow, 3.0, "dispatch", inc, team_id="medic-2")

    [incident] = command(flow, 4.0, cmd, inc, **args).incidents

    assert incident.state == state
    assert [a.state for a in incident.assignments] == [state]
    [(_, rejection)] = command(flow, 5.0, cmd, inc, **args).errors
    assert rejection.error.startswith("invalid_state")


def test_control_dismisses_a_detected_incident():
    flow = make_flow()
    inc = raise_incident(flow).incident_id

    [incident] = command(flow, 2.0, "dismiss", inc).incidents

    assert incident.state == "dismissed"


def test_the_role_of_an_action_marks_it_done():
    flow = make_flow()
    incident = confirmed_incident(flow, type="critical_density", sensor="fusion", evidence={"level": 3.0})
    pause = next(a for a in incident.actions if a.kind == "pause_show")

    [(_, rejection)] = command(flow, 3.0, "action_done", incident.incident_id, role="staff",
                               action_id=pause.action_id).errors
    assert rejection.error.startswith("forbidden")

    [after] = command(flow, 4.0, "action_done", incident.incident_id, role="stage_manager",
                      action_id=pause.action_id).incidents
    assert {a.kind: a.state for a in after.actions} == {
        "pause_show": "done", "pa_announcement": "proposed", "open_gate": "proposed"}
