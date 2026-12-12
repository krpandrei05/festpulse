"""Stand-in analyzers that report a fixed candidate on any input, to run central without ML."""

from __future__ import annotations

from fp_contracts.ml import AnalysisOut, CandidateOut, IncidentType

PIT = (312.4, 188.2)


class StubFallenPerson:
    name, version, method, window_s = "stub-fallen-person", "1", "rule", 10.0
    incident_types = (IncidentType.FALLEN_PERSON,)

    def analyze(self, window, stage) -> AnalysisOut:
        return AnalysisOut([CandidateOut(IncidentType.FALLEN_PERSON, 0.9, PIT, 1.0, (1,), {})], [])


class StubDensity:
    name, version, method, window_s = "stub-density", "1", "rule", 15.0
    incident_types = (IncidentType.CRITICAL_DENSITY,)

    def analyze(self, history, stage) -> list[CandidateOut]:
        # evidence["level"] as density-threshold reports it: 3 = critical
        return [CandidateOut(IncidentType.CRITICAL_DENSITY, 1.0, PIT, 2.0, (), {"level": 3.0})]


STUBS = {f"{cls.name}@{cls.version}": cls for cls in (StubFallenPerson, StubDensity)}
