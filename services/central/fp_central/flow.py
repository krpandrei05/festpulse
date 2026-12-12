"""The incident flow: candidates, commands and time in; incidents, alerts and audit out.

No MQTT and no clock: every call gets the time (Unix ms) and returns what central should
publish. Behaviour: docs/architecture.md sections 6.4, 7.6 and 10.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from fp_contracts.messages import (Actor, Alert, Candidate, ClientError, Command, Incident,
                                   StageContext, TeamPosition)

from fp_central.audit import AuditEntry

SYSTEM = Actor(role="system")
LEVELS = ("info", "attention", "critical")
CLOSED = ("resolved", "handed_over", "dismissed")
# a team's assignment moves one step at a time: command -> (state it needs, state it gives)
TEAM_STEPS = {
    "ack": ("dispatched", "acknowledged"),
    "en_route": ("acknowledged", "en_route"),
    "on_scene": ("en_route", "on_scene"),
}
HANDOVER_TO = ("smurd", "gendarmerie")


@dataclass(frozen=True)
class Params:
    max_gap_s: float = 2.5  # longest pause inside one sensor's run of candidates
    same_place_m: float = 5.0  # a run, and later an incident, takes candidates this close
    fresh_s: float = 3.0  # a source silent for longer no longer decides the location
    publish_move_m: float = 1.0  # a smaller move is not worth a new message
    pair_min_m: float = 3.0  # two sources: within max(pair_min_m, 2 * combined sigma) ...
    pair_window_s: float = 3.0  # ... and this close in time
    on_scene_m: float = 10.0  # an assigned team this close has arrived
    remind_s: float = 60.0  # an unanswered alert goes back to control this often
    quiet_s: float = 60.0  # after closing, the same type at the same spot is ignored
    clear_s: float = 600.0  # a closed incident stays published this long
    persist_s: dict[str, float] = field(default_factory=lambda: {
        # the analyzers of these types already require the signal over time
        "fallen_person": 1.0, "fight": 1.0, "critical_density": 1.0,
        "intrusion": 2.0, "smoke_fire": 2.0,
    })


@dataclass
class Outputs:
    incidents: list[Incident] = field(default_factory=list)
    alerts: list[Alert] = field(default_factory=list)
    errors: list[tuple[str, ClientError]] = field(default_factory=list)  # (client id, rejection)
    cleared: list[tuple[str, str]] = field(default_factory=list)  # (zone, incident id) to unpublish
    audit: list[AuditEntry] = field(default_factory=list)  # for AuditLog.append, in order

    def record(self, now_ms: int, action: str, incident_id: str | None, data: dict,
               actor: Actor = SYSTEM) -> None:
        self.audit.append(AuditEntry(now_ms, actor.model_dump(), action, incident_id, data))


class _Rejected(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")


@dataclass
class _Assignment:
    team_id: str
    reminded_ms: int  # dispatch, or the last reminder about it
    state: str = "dispatched"


@dataclass
class _Run:
    """One sensor repeatedly reporting the same thing."""

    first_ts: int
    last: Candidate


@dataclass
class _Record:
    """Central's state of one incident; the published Incident is built from it."""

    incident_id: str
    zone: str
    type: str
    level: str
    raised_by: str
    state: str = "detected"
    reminded_ms: int = 0  # raising, or the last reminder while still detected
    closed_ms: int | None = None
    sources: dict[str, Candidate] = field(default_factory=dict)  # latest per sensor
    ground: tuple[float, float] = (0.0, 0.0)
    sigma_m: float = 0.0
    published_ground: tuple[float, float] = (0.0, 0.0)
    actions: dict[str, dict] = field(default_factory=dict)  # action kind -> ProposedAction
    alerted: set[tuple[str, str]] = field(default_factory=set)  # (zone, role) already alerted
    assignments: list[_Assignment] = field(default_factory=list)  # the first one leads
    escalation: dict | None = None
    context: dict | None = None  # the stage's, when raised; shown, never used to decide
    suppression_logged: bool = False
    timeline: list[dict] = field(default_factory=list)

    def locate(self, fresh_ms: float) -> None:
        """Take the position of the most certain source among those still reporting."""
        newest = max(c.ts for c in self.sources.values())
        best = min((c for c in self.sources.values() if newest - c.ts <= fresh_ms),
                   key=lambda c: (c.sigma_m, -c.ts))
        self.ground, self.sigma_m = best.ground, best.sigma_m


class IncidentFlow:
    def __init__(self, site, teams, procedures, new_id, params: Params | None = None):
        self.site = site
        self.teams = teams
        self.procedures = procedures
        self.new_id = new_id
        self.params = params or Params()
        self._runs: list[_Run] = []
        self._incidents: dict[str, _Record] = {}
        self._stages: dict[str, StageContext] = {}

    def candidate(self, candidate: Candidate, now_ms: int) -> Outputs:
        out = Outputs()
        record = self._open_near(candidate)
        if record:
            self._attach(record, candidate, now_ms, out)
            return out
        closed = self._quiet_spot(candidate, now_ms)
        if closed:
            if not closed.suppression_logged:
                closed.suppression_logged = True
                out.record(now_ms, "candidate_suppressed", closed.incident_id,
                           {"sensor_id": candidate.sensor_id, "candidate_id": candidate.candidate_id})
            return out
        run = self._extend_run(candidate)
        partners = self._partners(run)
        if partners:
            self._raise([r.last for r in partners] + [run.last], "two_sources", now_ms, out)
            self._runs = [r for r in self._runs if r is not run and r not in partners]
        elif candidate.ts - run.first_ts >= self.params.persist_s[candidate.type] * 1000:
            self._runs.remove(run)
            self._raise([run.last], "persistence", now_ms, out)
        return out

    def command(self, command: Command, now_ms: int) -> Outputs:
        out = Outputs()
        try:
            record = self._incidents.get(command.incident_id)
            if record is None:
                raise _Rejected("unknown_incident", command.incident_id)
            self._apply(record, command, now_ms, out)
            # ahead of the alerts the command caused
            out.record(now_ms, command.cmd, record.incident_id,
                       {**command.args, "state": record.state}, command.actor)
            out.audit.insert(0, out.audit.pop())
        except _Rejected as rejected:
            out.errors.append((command.client_id, ClientError(
                v=1, ts=now_ms, request_id=command.request_id, error=str(rejected))))
            out.record(now_ms, "command_rejected", command.incident_id,
                       {"cmd": command.cmd, "request_id": command.request_id,
                        "error": str(rejected)}, command.actor)
        return out

    def stage_context(self, context: StageContext) -> None:
        """Remembered for the incidents of the stage's zones. It never blocks or delays one."""
        self._stages[context.stage_id] = context

    def team_position(self, team_id: str, position: TeamPosition, now_ms: int) -> Outputs:
        out = Outputs()
        for record in self._incidents.values():
            if record.state in CLOSED or math.dist(record.ground, position.ground) > self.params.on_scene_m:
                continue
            for assignment in record.assignments:
                if assignment.team_id == team_id and assignment.state in ("acknowledged", "en_route"):
                    assignment.state = "on_scene"
                    if assignment is record.assignments[0]:
                        self._move(record, "on_scene", SYSTEM, now_ms)
                    out.record(now_ms, "on_scene", record.incident_id,
                               {"team_id": team_id, "state": record.state})
                    self._publish(record, now_ms, out)
        return out

    def tick(self, now_ms: int) -> Outputs:
        """What is due by now: reminders to control and closed incidents to unpublish."""
        out = Outputs()
        remind_ms = self.params.remind_s * 1000
        for incident_id, record in list(self._incidents.items()):
            if record.closed_ms is not None:
                if now_ms - record.closed_ms >= self.params.clear_s * 1000:
                    out.cleared.append((record.zone, incident_id))
                    del self._incidents[incident_id]
                continue
            waiting = [record] if record.state == "detected" else [
                a for a in record.assignments if a.state == "dispatched"]
            due = [w for w in waiting if now_ms - w.reminded_ms >= remind_ms]
            if due:
                for w in due:
                    w.reminded_ms = now_ms
                self._alert(record, "control", record.zone, now_ms, out, kind="reminder")
        return out

    # --- commands ------------------------------------------------------------

    def _apply(self, record: _Record, c: Command, now_ms: int, out: Outputs) -> None:
        if c.cmd in ("confirm", "dismiss"):
            self._allow(c.actor.role == "control", "forbidden", f"{c.cmd} is for control")
            self._allow(record.state == "detected", "invalid_state", "incident is not detected")
            self._move(record, "confirmed" if c.cmd == "confirm" else "dismissed", c.actor, now_ms)
            self._publish(record, now_ms, out)
            if c.cmd == "confirm":
                self._alert_field(record, now_ms, out)
            return
        self._allow(record.state != "detected", "invalid_state", "incident is not confirmed")
        self._allow(record.state not in CLOSED, "invalid_state", "incident is closed")
        if c.cmd == "dispatch":
            self._dispatch(record, c, now_ms, out)
            return
        if c.cmd == "request_reinforcement":
            self._request_reinforcement(record, c, now_ms, out)
            return
        if c.cmd == "accept_reinforcement":
            self._accept_reinforcement(record, c, now_ms)
        elif c.cmd in ("action_done", "action_declined"):
            self._answer_action(record, c)
        elif c.cmd in TEAM_STEPS:
            assignment = self._assignment_of(record, c)
            needed, given = TEAM_STEPS[c.cmd]
            self._allow(assignment.state == needed, "invalid_state", f"assignment is not {needed}")
            assignment.state = given
            if assignment is record.assignments[0]:
                self._move(record, given, c.actor, now_ms)
        elif c.cmd in ("resolve", "handover"):
            self._close(record, c, now_ms)
        else:
            raise _Rejected("invalid_state", f"{c.cmd} is not possible")
        self._publish(record, now_ms, out)

    def _dispatch(self, record: _Record, c: Command, now_ms: int, out: Outputs) -> None:
        self._allow(c.actor.role == "control", "forbidden", "dispatch is for control")
        team_id = c.args.get("team_id")
        self._allow(isinstance(team_id, str), "bad_args", "dispatch needs team_id")
        team = self.teams.get(team_id)
        self._allow(team is not None, "unknown_team", team_id)
        self._allow(all(a.team_id != team_id for a in record.assignments),
                    "invalid_state", f"{team_id} is already assigned")
        record.assignments.append(_Assignment(team_id, reminded_ms=now_ms))
        if len(record.assignments) == 1:
            self._move(record, "dispatched", c.actor, now_ms)
        self._publish(record, now_ms, out)
        # Field subscribes to its team's zones, so a team from elsewhere is told there
        zone = record.zone if team.covers(record.zone) else team.zones[0]
        kind = "update" if (zone, team.role) in record.alerted else "new"
        self._alert(record, team.role, zone, now_ms, out, kind=kind)

    def _request_reinforcement(self, record: _Record, c: Command, now_ms: int, out: Outputs) -> None:
        self._allow(not record.escalation or record.escalation["state"] == "closed",
                    "invalid_state", "a request is already open")
        if c.actor.role == "control":
            asked = c.args.get("role")
            roles = [asked] if asked else list(dict.fromkeys(
                self.teams[a.team_id].role for a in record.assignments))
            self._allow(bool(roles) and all(any(t.role == r for t in self.teams.values()) for r in roles),
                        "bad_args", "say which role is needed")
        else:
            self._assignment_of(record, c)
            roles = [c.actor.role]
        zone_config = self.site.zones.get(record.zone)
        zones = list(zone_config.adjacent) if zone_config else []
        record.escalation = {"state": "open", "roles": roles, "zones": zones,
                             "requested_by": c.actor.model_dump(), "ts": now_ms}
        self._publish(record, now_ms, out)
        for zone in zones:
            for role in roles:
                if any(t.role == role and t.covers(zone) for t in self.teams.values()):
                    self._alert(record, role, zone, now_ms, out, kind="reinforcement")
        self._alert(record, "control", record.zone, now_ms, out, kind="reinforcement")

    def _accept_reinforcement(self, record: _Record, c: Command, now_ms: int) -> None:
        escalation = record.escalation
        self._allow(bool(escalation) and escalation["state"] == "open",
                    "invalid_state", "no open request")
        team = self.teams.get(c.actor.team_id or "")
        self._allow(team is not None and team.role == c.actor.role and team.role in escalation["roles"]
                    and any(team.covers(z) for z in escalation["zones"]),
                    "forbidden", "this request is for the same role in an adjacent zone")
        self._allow(all(a.team_id != team.id for a in record.assignments),
                    "invalid_state", f"{team.id} is already assigned")
        # accepting is also the acknowledgement, so no reminder follows
        record.assignments.append(_Assignment(team.id, reminded_ms=now_ms, state="acknowledged"))
        if len(record.assignments) == 1:
            self._move(record, "acknowledged", c.actor, now_ms)
        escalation["state"] = "closed"

    def _assignment_of(self, record: _Record, c: Command) -> _Assignment:
        for assignment in record.assignments:
            if assignment.team_id == c.actor.team_id and self.teams[assignment.team_id].role == c.actor.role:
                return assignment
        raise _Rejected("forbidden", "only an assigned team may do this")

    def _close(self, record: _Record, c: Command, now_ms: int) -> None:
        state = "resolved" if c.cmd == "resolve" else "handed_over"
        if state == "handed_over":
            self._allow(c.args.get("to") in HANDOVER_TO, "bad_args", f"handover needs to: {HANDOVER_TO}")
        if c.actor.role != "control":
            assignment = self._assignment_of(record, c)
            self._allow(assignment.state == "on_scene", "invalid_state", "the team is not on scene")
            if assignment is not record.assignments[0]:
                assignment.state = state  # a supporting team leaves, the incident stays open
                return
        for assignment in record.assignments:
            assignment.state = state
        self._move(record, state, c.actor, now_ms)

    def _answer_action(self, record: _Record, c: Command) -> None:
        action = next((a for a in record.actions.values()
                       if a["action_id"] == c.args.get("action_id")), None)
        self._allow(action is not None, "bad_args", "unknown action_id")
        self._allow(c.actor.role == action["role"], "forbidden", f"this action is for {action['role']}")
        self._allow(action["state"] == "proposed", "invalid_state", f"action is {action['state']}")
        action["state"] = "done" if c.cmd == "action_done" else "declined"

    @staticmethod
    def _allow(condition: bool, code: str, detail: str) -> None:
        if not condition:
            raise _Rejected(code, detail)

    def _move(self, record: _Record, state: str, actor, now_ms: int) -> None:
        if state != record.state:
            record.state = state
            if state in CLOSED:
                record.closed_ms = now_ms
            record.timeline.append({"state": state, "ts": now_ms, "actor": actor.model_dump()})

    # --- raising -------------------------------------------------------------

    def _extend_run(self, c: Candidate) -> _Run:
        p = self.params
        keep_ms = max(p.max_gap_s, p.pair_window_s) * 1000
        self._runs = [r for r in self._runs if c.ts - r.last.ts <= keep_ms]
        for run in self._runs:
            if (run.last.sensor_id == c.sensor_id and run.last.type == c.type
                    and c.ts - run.last.ts <= p.max_gap_s * 1000
                    and math.dist(run.last.ground, c.ground) <= p.same_place_m):
                run.last = c
                return run
        run = _Run(first_ts=c.ts, last=c)
        self._runs.append(run)
        return run

    def _partners(self, run: _Run) -> list[_Run]:
        """Runs of the same type from other sensors that agree with this one in space and time."""
        p, c = self.params, run.last
        return [
            r for r in self._runs
            if r.last.sensor_id != c.sensor_id and r.last.type == c.type
            and abs(c.ts - r.last.ts) <= p.pair_window_s * 1000
            and math.dist(r.last.ground, c.ground)
            <= max(p.pair_min_m, 2 * math.hypot(r.last.sigma_m, c.sigma_m))
        ]

    def _raise(self, candidates: list[Candidate], raised_by: str, now_ms: int, out: Outputs) -> None:
        first = candidates[-1]
        record = _Record(
            incident_id=self.new_id("inc"), zone=first.zone, type=first.type,
            level=max((self._level_of(c) for c in candidates), key=LEVELS.index),
            raised_by=raised_by, reminded_ms=now_ms,
            sources={c.sensor_id: c for c in candidates},
            timeline=[{"state": "detected", "ts": now_ms, "actor": {"role": "system"}}],
        )
        record.locate(self.params.fresh_s * 1000)
        zone = self.site.zones.get(record.zone)
        stage = self._stages.get(zone.stage) if zone and zone.stage else None
        if stage:
            record.context = {"stage_id": stage.stage_id, "readiness": stage.readiness,
                              "since_drop_s": stage.since_drop_s}
        self._incidents[record.incident_id] = record
        self._propose_actions(record)
        out.record(now_ms, "incident_raised", record.incident_id, {
            "type": record.type, "level": record.level, "zone": record.zone,
            "raised_by": raised_by, "sensors": list(record.sources)})
        self._publish(record, now_ms, out)
        self._alert(record, "control", record.zone, now_ms, out)

    # --- attaching -----------------------------------------------------------

    def _open_near(self, c: Candidate) -> _Record | None:
        near = [r for r in self._incidents.values()
                if r.state not in CLOSED and self._same_spot(r, c)]
        return min(near, key=lambda r: math.dist(r.ground, c.ground), default=None)

    def _same_spot(self, record: _Record, c: Candidate) -> bool:
        return record.type == c.type and math.dist(record.ground, c.ground) <= self.params.same_place_m

    def _quiet_spot(self, c: Candidate, now_ms: int) -> _Record | None:
        """The just-closed incident that this candidate repeats, if any."""
        return next((r for r in self._incidents.values()
                     if r.closed_ms is not None and now_ms - r.closed_ms < self.params.quiet_s * 1000
                     and self._same_spot(r, c)), None)

    def _attach(self, record: _Record, c: Candidate, now_ms: int, out: Outputs) -> None:
        new_source = c.sensor_id not in record.sources
        record.sources[c.sensor_id] = c
        record.locate(self.params.fresh_s * 1000)
        level = self._level_of(c)
        raised = LEVELS.index(level) > LEVELS.index(record.level)  # a level never drops
        if raised:
            record.level = level
            self._propose_actions(record)
            out.record(now_ms, "level_raised", record.incident_id, {"level": level})
        if new_source:
            out.record(now_ms, "source_added", record.incident_id,
                       {"sensor_id": c.sensor_id, "candidate_id": c.candidate_id})
        moved = math.dist(record.ground, record.published_ground) > self.params.publish_move_m
        if new_source or raised or moved:
            self._publish(record, now_ms, out)
        if raised:
            for zone, role in sorted(record.alerted):
                self._alert(record, role, zone, now_ms, out, kind="update")
            if record.state != "detected":
                self._alert_field(record, now_ms, out)

    # --- levels, actions, alerts ---------------------------------------------

    def _level_of(self, c: Candidate) -> str:
        # density-threshold marks a crush with evidence["level"] = 3 (2 = attention)
        if c.type == "critical_density" and c.evidence.get("level", 0) >= 3:
            return "critical"
        return self.procedures[c.type].level

    def _propose_actions(self, record: _Record) -> None:
        for action in self.procedures[record.type].levels[record.level].actions:
            if action.kind not in record.actions:
                record.actions[action.kind] = {
                    "action_id": self.new_id("act"), "kind": action.kind, "role": action.role,
                    "text": action.text.format(zone=record.zone), "state": "proposed",
                }

    def _alert_field(self, record: _Record, now_ms: int, out: Outputs) -> None:
        """After confirmation: the zone's roles and the roles that have an action, each once."""
        roles = list(self.procedures[record.type].levels[record.level].alert_roles)
        roles += [a["role"] for a in record.actions.values()]
        for role in dict.fromkeys(roles):
            if (record.zone, role) not in record.alerted:
                self._alert(record, role, record.zone, now_ms, out)

    def _alert(self, record: _Record, role: str, zone: str, now_ms: int, out: Outputs,
               kind: str = "new") -> None:
        record.alerted.add((zone, role))
        alert_id = self.new_id("alrt")
        out.record(now_ms, "alert_sent", record.incident_id,
                   {"alert_id": alert_id, "role": role, "zone": zone, "kind": kind})
        out.alerts.append(Alert(
            v=1, ts=now_ms, alert_id=alert_id, incident_id=record.incident_id,
            zone=zone, role=role, level=record.level,
            title=f"{self.procedures[record.type].title} at {record.zone}",
            location={"ground": record.ground, "sigma_m": record.sigma_m}, kind=kind,
        ))

    # --- publishing ----------------------------------------------------------

    def _publish(self, record: _Record, now_ms: int, out: Outputs) -> None:
        record.published_ground = record.ground
        out.incidents.append(Incident(
            v=1, ts=now_ms, incident_id=record.incident_id, zone=record.zone, type=record.type,
            level=record.level, state=record.state, raised_by=record.raised_by,
            location={"ground": record.ground, "sigma_m": record.sigma_m}, context=record.context,
            sources=[{"sensor_id": c.sensor_id, "candidate_id": c.candidate_id,
                      "conf": c.conf, "method": c.method} for c in record.sources.values()],
            timeline=list(record.timeline),
            assignments=[{"team_id": a.team_id, "state": a.state} for a in record.assignments],
            actions=[dict(a) for a in record.actions.values()], missions=[], clips=[],
            escalation=dict(record.escalation) if record.escalation else None,
        ))
