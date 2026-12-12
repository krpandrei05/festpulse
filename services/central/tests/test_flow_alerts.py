"""Levels, actions and who is alerted (docs/architecture.md section 7.6)."""

from helpers import feed, make_flow, raise_incident


def alerted(out):
    return [(a.role, a.zone, a.kind) for a in out.alerts]


def test_a_new_incident_alerts_control_only():
    flow = make_flow()
    feed(flow, 0.0)
    feed(flow, 0.5)

    out = feed(flow, 1.0)

    [alert] = out.alerts
    assert alerted(out) == [("control", "main-front", "new")]
    assert alert.incident_id == out.incidents[0].incident_id
    assert (alert.level, alert.title) == ("critical", "Fallen person at main-front")


def test_a_critical_density_candidate_raises_a_critical_incident():
    flow = make_flow()

    incident = raise_incident(flow, type="critical_density", sensor="fusion", evidence={"level": 3.0})

    assert incident.level == "critical"
    assert sorted((a.kind, a.role) for a in incident.actions) == [
        ("open_gate", "staff"), ("pa_announcement", "announcer"), ("pause_show", "stage_manager")]
    assert {a.state for a in incident.actions} == {"proposed"}
    assert "Critical risk at main-front. Recommendation: pause show." in [a.text for a in incident.actions]


def test_density_rises_to_critical_once_and_never_drops():
    flow = make_flow()
    first = raise_incident(flow, type="critical_density", sensor="fusion", evidence={"level": 2.0})
    assert first.level == "attention"
    assert [a.kind for a in first.actions] == ["open_gate"]

    out = feed(flow, 1.5, type="critical_density", sensor="fusion", evidence={"level": 3.0})

    [incident] = out.incidents
    assert incident.level == "critical"
    assert sorted(a.kind for a in incident.actions) == ["open_gate", "pa_announcement", "pause_show"]
    assert alerted(out) == [("control", "main-front", "update")]

    after = feed(flow, 2.0, type="critical_density", sensor="fusion", evidence={"level": 2.0})
    assert after.incidents == [] and after.alerts == []
