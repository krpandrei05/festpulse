"""Builders for the incident-flow tests: a flow on the fixture site and short message factories."""

import itertools
from pathlib import Path

from fp_contracts.messages import Candidate, Command, TeamPosition

from fp_central.config import load_procedures, load_site, load_teams
from fp_central.flow import IncidentFlow

FIXTURES = Path(__file__).parent / "fixtures"
CONFIG = Path(__file__).parents[3] / "config"
T0 = 1_765_564_800_000  # ms
PIT = (312.4, 188.2)


def ms(t_s):
    return T0 + round(t_s * 1000)


def make_flow():
    counter = itertools.count(1)
    return IncidentFlow(
        site=load_site(FIXTURES / "site.yaml"),
        teams=load_teams(FIXTURES / "teams.yaml"),
        procedures=load_procedures(CONFIG / "procedures.yaml"),
        new_id=lambda prefix: f"{prefix}-{next(counter)}",
    )


def candidate(t_s, sensor="cam-foh-1", type="fallen_person", ground=PIT, sigma=0.8,
              zone="main-front", conf=0.7, evidence=None):
    return Candidate(
        v=1, ts=ms(t_s), candidate_id=f"cand-{sensor}-{t_s}", sensor_id=sensor, zone=zone,
        type=type, conf=conf, ground=ground, sigma_m=sigma, track_ids=[1],
        analyzer="stub@1", method="rule", evidence=evidence or {},
    )


def feed(flow, t_s, **kwargs):
    """One candidate, handled at its own time."""
    c = candidate(t_s, **kwargs)
    return flow.candidate(c, c.ts)


def raise_incident(flow, t_s=0.0, **kwargs):
    """Three candidates half a second apart from one sensor (enough for every type but intrusion)."""
    for dt in (0.0, 0.5):
        feed(flow, t_s + dt, **kwargs)
    return feed(flow, t_s + 1.0, **kwargs).incidents[0]


def command(flow, t_s, cmd, incident_id, role="control", team=None, args=None, **more):
    """role and team say who sends it; the command's own arguments are keywords, or args."""
    c = Command(
        v=1, ts=ms(t_s), request_id=f"req-{cmd}-{t_s}", client_id=f"{role}-app", incident_id=incident_id,
        cmd=cmd, args={**more, **(args or {})}, actor={"role": role, "team_id": team, "user": None if team else "op-1"},
    )
    return flow.command(c, c.ts)


def confirmed_incident(flow, **kwargs):
    incident = raise_incident(flow, **kwargs)
    return command(flow, 2.0, "confirm", incident.incident_id).incidents[0]


def move_team(flow, t_s, ground, team="medic-2"):
    return flow.team_position(team, TeamPosition(v=1, ts=ms(t_s), ground=ground, accuracy_m=3.0), ms(t_s))
