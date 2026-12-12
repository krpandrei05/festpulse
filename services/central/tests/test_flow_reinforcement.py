"""Zone escalation (docs/architecture.md section 10). Fixture: medic-2 covers main-front,
medic-1 covers the adjacent main-golden."""

from helpers import command, confirmed_incident, make_flow


def medic_on_it(flow):
    inc = confirmed_incident(flow).incident_id
    command(flow, 3.0, "dispatch", inc, team_id="medic-2")
    return inc


def test_a_team_asks_for_help_from_the_adjacent_zones():
    flow = make_flow()
    inc = medic_on_it(flow)

    out = command(flow, 4.0, "request_reinforcement", inc, role="medic", team="medic-2", reason="two down")

    escalation = out.incidents[0].escalation
    assert (escalation.state, escalation.roles, escalation.zones) == ("open", ["medic"], ["main-golden"])
    assert escalation.requested_by.team_id == "medic-2"
    assert [(a.role, a.zone, a.kind) for a in out.alerts] == [
        ("medic", "main-golden", "reinforcement"), ("control", "main-front", "reinforcement")]


def test_the_first_adjacent_team_to_accept_joins_and_closes_the_request():
    flow = make_flow()
    inc = medic_on_it(flow)
    command(flow, 4.0, "request_reinforcement", inc, role="medic", team="medic-2")

    [incident] = command(flow, 5.0, "accept_reinforcement", inc, role="medic", team="medic-1").incidents

    assert [(a.team_id, a.state) for a in incident.assignments] == [
        ("medic-2", "dispatched"), ("medic-1", "acknowledged")]
    assert incident.escalation.state == "closed"
    [(_, rejection)] = command(flow, 6.0, "accept_reinforcement", inc, role="medic", team="medic-1").errors
    assert rejection.error.startswith("invalid_state")


def test_only_the_asked_role_from_an_adjacent_zone_may_accept():
    flow = make_flow()
    inc = medic_on_it(flow)
    command(flow, 4.0, "request_reinforcement", inc, role="medic", team="medic-2")

    [(_, rejection)] = command(flow, 5.0, "accept_reinforcement", inc,
                               role="steward", team="steward-1").errors

    assert rejection.error.startswith("forbidden")


def test_control_asks_for_more_of_the_roles_already_dispatched():
    flow = make_flow()
    inc = medic_on_it(flow)

    [incident] = command(flow, 4.0, "request_reinforcement", inc).incidents

    assert incident.escalation.roles == ["medic"]
    [(_, rejection)] = command(flow, 5.0, "request_reinforcement", inc).errors
    assert rejection.error.startswith("invalid_state")  # already open


def test_control_must_say_which_role_when_no_team_is_assigned():
    flow = make_flow()
    inc = confirmed_incident(flow).incident_id

    [(_, rejection)] = command(flow, 4.0, "request_reinforcement", inc).errors
    assert rejection.error.startswith("bad_args")

    [incident] = command(flow, 5.0, "request_reinforcement", inc, args={"role": "medic"}).incidents
    assert incident.escalation.roles == ["medic"]
