"""Hosting analyzers (docs/architecture.md sections 6.4 and 12)."""

import itertools

import numpy as np

from fp_contracts.ml import (AnalysisOut, Box, CandidateOut, FrameObs, GroundGrid, IncidentType,
                             SensorWindow, TrackObs)

from fp_central.audit import AuditLog, verify
from fp_central.host import AnalyzerHost, load_analyzers
from helpers import PIT, command, make_flow, ms


def new_ids():
    counter = itertools.count(1)
    return lambda prefix: f"{prefix}-{next(counter)}"


def window(sensor, end_s, seconds=8.0, cls="person_down", ground=PIT, zone="main-front"):
    """One track seen at 5 fps up to end_s, lying still."""
    times = [end_s - seconds + i * 0.2 for i in range(round(seconds * 5) + 1)]
    frames = [FrameObs(ts=ms(t) / 1000, frame_id=i, tracks=[
        TrackObs(track_id=1, box=Box(600, 400, 660, 430, 0.8, cls), ground=ground, sigma_m=0.8)])
        for i, t in enumerate(times)]
    return SensorWindow(sensor, zone, "rgb", 12.0, (1280, 720), frames)


def grid(t_s, zone="main-front"):
    return GroundGrid(zone, ms(t_s) / 1000, (280.0, 140.0), 2.0, np.full((2, 2), 6.0, np.float32), None)


class Spy:
    name, version, method, window_s = "spy", "1", "rule", 2.0
    incident_types = (IncidentType.FIGHT,)

    def __init__(self):
        self.seen = []

    def analyze(self, window, stage):
        self.seen.append(window)
        return AnalysisOut([CandidateOut(IncidentType.FIGHT, 0.55, PIT, 1.0, (1, 2), {"x": 1.0})], [])


def test_a_candidate_names_its_sensor_zone_analyzer_and_data_time():
    host = AnalyzerHost([Spy()], new_ids())

    [c] = host.run(ms(12.0), windows=[window("cam-foh-1", 10.0)])

    assert (c.sensor_id, c.zone, c.type, c.analyzer, c.method) == (
        "cam-foh-1", "main-front", "fight", "spy@1", "rule")
    assert (c.ts, c.ground, c.track_ids, c.evidence) == (ms(10.0), PIT, [1, 2], {"x": 1.0})


def test_an_analyzer_sees_only_its_own_window_length():
    spy = Spy()

    AnalyzerHost([spy], new_ids()).run(ms(10.0), windows=[window("cam-foh-1", 10.0)])

    [seen] = spy.seen
    assert seen.frames[-1].ts - seen.frames[0].ts <= 2.0 + 1e-6
    assert seen.frames[-1].ts == ms(10.0) / 1000


def test_sensor_analyzers_run_at_2_hz_and_zone_analyzers_at_1_hz():
    host = AnalyzerHost(load_analyzers("stub-fallen-person@1,stub-density@1"), new_ids())
    by_type = {"fallen_person": 0, "critical_density": 0}

    for tenth in range(20):  # called at 10 Hz for 2 s
        t = tenth / 10
        for c in host.run(ms(t), windows=[window("cam-foh-1", t)], grids={"main-front": [grid(t)]}):
            by_type[c.type] += 1

    assert by_type == {"fallen_person": 4, "critical_density": 2}


def test_a_zone_analyzer_speaks_for_the_fused_map():
    host = AnalyzerHost(load_analyzers("stub-density@1"), new_ids())

    [c] = host.run(ms(5.0), grids={"main-front": [grid(5.0)]})

    assert (c.sensor_id, c.zone, c.evidence["level"]) == ("fusion", "main-front", 3.0)


def run_the_pit(spec, tmp_path, sensors=("cam-foh-1", "drone-t1-rgb")):
    """Central's loop for a person lying in the pit, from windows to the audit file."""
    host, flow = AnalyzerHost(load_analyzers(spec), new_ids()), make_flow()
    log, published = AuditLog(tmp_path / "audit.jsonl"), {}

    def keep(out):
        published.update({i.incident_id: i for i in out.incidents})
        for entry in out.audit:
            log.append(entry)

    for half in range(1, 9):
        t = half / 2
        for c in host.run(ms(t), windows=[window(s, t) for s in sensors]):
            keep(flow.candidate(c, ms(t)))
        keep(flow.tick(ms(t)))
    [incident] = published.values()
    keep(command(flow, 5.0, "confirm", incident.incident_id))
    [incident] = published.values()
    return incident, log.path


def test_a_fallen_person_run_ends_in_one_confirmed_critical_incident_with_an_audit_log(tmp_path):
    incident, audit_file = run_the_pit("stub-fallen-person@1", tmp_path)

    assert (incident.type, incident.level, incident.state) == ("fallen_person", "critical", "confirmed")
    assert incident.raised_by == "two_sources"
    assert verify(audit_file)
    assert '"action": "confirm"' in audit_file.read_text(encoding="utf-8")


def test_the_real_rule_twin_replaces_the_stub_by_configuration_alone(tmp_path):
    incident, audit_file = run_the_pit("lying-persistence@1", tmp_path, sensors=("cam-foh-1",))

    assert (incident.type, incident.raised_by, incident.state) == (
        "fallen_person", "persistence", "confirmed")
    assert incident.location.ground == PIT
    assert verify(audit_file)
