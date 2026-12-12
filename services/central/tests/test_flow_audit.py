"""What the incident flow records (docs/architecture.md section 6.4, item 9)."""

from helpers import command, feed, make_flow, move_team, ms, raise_incident


def actions(out):
    return [e.action for e in out.audit]


def test_raising_records_the_incident_and_its_alert():
    flow = make_flow()
    feed(flow, 0.0)
    feed(flow, 0.5)

    out = feed(flow, 1.0)

    assert actions(out) == ["incident_raised", "alert_sent"]
    raised, alert = out.audit
    assert (raised.ts, raised.actor, raised.incident_id) == (
        ms(1.0), {"role": "system", "team_id": None, "user": None}, out.incidents[0].incident_id)
    assert raised.data == {"type": "fallen_person", "level": "critical", "zone": "main-front",
                           "raised_by": "persistence", "sensors": ["cam-foh-1"]}
    assert (alert.data["role"], alert.data["kind"]) == ("control", "new")


def test_commands_are_recorded_with_who_sent_them_even_when_rejected():
    flow = make_flow()
    inc = raise_incident(flow).incident_id

    confirmed = command(flow, 2.0, "confirm", inc)
    rejected = command(flow, 3.0, "confirm", inc)

    [entry] = confirmed.audit
    assert (entry.action, entry.actor["user"], entry.data["state"]) == ("confirm", "op-1", "confirmed")
    [refusal] = rejected.audit
    assert (refusal.action, refusal.data["cmd"]) == ("command_rejected", "confirm")
    assert refusal.data["error"].startswith("invalid_state")


def test_a_new_source_and_a_higher_level_are_recorded_but_repeats_are_not():
    flow = make_flow()
    raise_incident(flow, type="critical_density", sensor="fusion", evidence={"level": 2.0})

    assert actions(feed(flow, 1.5, type="critical_density", sensor="fusion", evidence={"level": 2.0})) == []
    assert actions(feed(flow, 2.0, type="critical_density", sensor="cam-pole-2")) == ["source_added"]
    out = feed(flow, 2.5, type="critical_density", sensor="fusion", evidence={"level": 3.0})
    assert actions(out) == ["level_raised", "alert_sent"]


def test_an_ignored_repeat_of_a_closed_incident_is_recorded_once():
    flow = make_flow()
    inc = raise_incident(flow).incident_id
    command(flow, 2.0, "dismiss", inc)

    first, again = feed(flow, 3.0), feed(flow, 3.5)

    assert actions(first) == ["candidate_suppressed"]
    assert first.audit[0].incident_id == inc
    assert actions(again) == []


def test_reminders_and_arrivals_are_recorded():
    flow = make_flow()
    inc = raise_incident(flow).incident_id

    assert actions(flow.tick(ms(61.0))) == ["alert_sent"]
    command(flow, 62.0, "confirm", inc)
    command(flow, 63.0, "dispatch", inc, team_id="medic-2")
    command(flow, 64.0, "ack", inc, role="medic", team="medic-2")
    out = move_team(flow, 65.0, (312.0, 188.0))
    assert actions(out) == ["on_scene"]
    assert out.audit[0].data == {"team_id": "medic-2", "state": "on_scene"}
