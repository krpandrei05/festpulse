"""Runs the centrally hosted analyzers and turns their output into Candidate messages.

Sensor analyzers run at 2 Hz on each (sensor, zone) window, zone analyzers at 1 Hz on each
zone's ground-map history (docs/architecture.md section 6.4). The caller keeps the windows and
maps; which analyzers run is FP_CENTRAL_ANALYZERS. Activities are not published yet.
"""

from __future__ import annotations

import inspect
from dataclasses import replace
from typing import Mapping, Sequence

from festpulse_ml import registry
from fp_contracts.messages import Candidate
from fp_contracts.ml import CandidateOut, GroundGrid, SensorWindow, StageContext

from fp_central.stubs import STUBS

SENSOR_PERIOD_MS = 500
ZONE_PERIOD_MS = 1000
FUSION = "fusion"  # the "sensor" of a candidate computed from the fused ground map


def load_analyzers(spec: str) -> list:
    """The analyzers of a "name@version,..." list: a stub from here, the rest from festpulse_ml."""
    refs = [r.strip() for r in spec.split(",") if r.strip()]
    return [STUBS[r]() if r in STUBS else registry.load(r) for r in refs]


def _is_zone_analyzer(analyzer) -> bool:
    # the two Protocols of fp_contracts.ml differ in what analyze takes first
    return next(iter(inspect.signature(analyzer.analyze).parameters)) == "history"


class AnalyzerHost:
    def __init__(self, analyzers: Sequence, new_id):
        self.new_id = new_id
        self._zone = [a for a in analyzers if _is_zone_analyzer(a)]
        self._sensor = [a for a in analyzers if not _is_zone_analyzer(a)]
        self._sensor_ran = self._zone_ran = None

    def run(self, now_ms: int, windows: Sequence[SensorWindow] = (),
            grids: Mapping[str, Sequence[GroundGrid]] | None = None,
            stages: Mapping[str, StageContext] | None = None) -> list[Candidate]:
        """Call often; each kind of analyzer runs when its period has passed.
        windows and grids are oldest first; stages is keyed by zone."""
        stages = stages or {}
        out: list[Candidate] = []
        if self._sensor_ran is None or now_ms - self._sensor_ran >= SENSOR_PERIOD_MS:
            self._sensor_ran = now_ms
            for window in windows:
                if not window.frames:
                    continue
                end = window.frames[-1].ts
                for a in self._sensor:
                    seen = replace(window, frames=[f for f in window.frames if end - f.ts <= a.window_s])
                    found = a.analyze(seen, stages.get(window.zone_id)).candidates
                    out += [self._message(a, c, window.sensor_id, window.zone_id, end) for c in found]
        if self._zone_ran is None or now_ms - self._zone_ran >= ZONE_PERIOD_MS:
            self._zone_ran = now_ms
            for zone, history in (grids or {}).items():
                if not history:
                    continue
                end = history[-1].ts
                for a in self._zone:
                    seen = [g for g in history if end - g.ts <= a.window_s]
                    out += [self._message(a, c, FUSION, zone, end)
                            for c in a.analyze(seen, stages.get(zone))]
        return out

    def _message(self, analyzer, c: CandidateOut, sensor_id: str, zone: str, ts_s: float) -> Candidate:
        # stamped with the time of the data, so a stalled camera cannot build up persistence
        return Candidate(
            v=1, ts=round(ts_s * 1000), candidate_id=self.new_id("cand"), sensor_id=sensor_id,
            zone=zone, type=c.type.value, conf=c.conf, ground=c.ground, sigma_m=c.sigma_m,
            track_ids=list(c.track_ids), analyzer=f"{analyzer.name}@{analyzer.version}",
            method=analyzer.method, evidence=c.evidence,
        )
