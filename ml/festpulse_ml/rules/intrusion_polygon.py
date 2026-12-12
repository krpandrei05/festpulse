"""intrusion-polygon@1: a person inside a restricted area (DD §8, architecture §12).

The areas are `restricted_areas` of config/site.yaml (site frame, metres); the host reads
them and passes them in (required: ValueError without them), so the analyzer does no I/O. Frame-level rule: it reports where each
track is now, and central adds the persistence (architecture §6.4).
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from fp_contracts.ml import AnalysisOut, CandidateOut, IncidentType, SensorWindow, StageContext
from festpulse_ml.rules.tracks import series, window_end


class IntrusionPolygon:
    name = "intrusion-polygon"
    version = "1"
    method = "rule"
    incident_types = (IncidentType.INTRUSION,)
    window_s = 2.0

    def __init__(self, areas: Sequence[Sequence[tuple[float, float]]] = (), max_age_s: float = 1.5):
        self.max_age_s = max_age_s      # a track not seen for longer is gone
        polygons = [np.asarray(a, dtype=float) for a in areas]
        if not polygons or any(len(p) < 3 for p in polygons):
            raise ValueError("intrusion-polygon@1 needs areas=[polygon, ...], each with 3 or more "
                             "vertices (restricted_areas of config/site.yaml)")
        # the edges of every area in one array, so all tracks are tested at once
        self._from = np.concatenate(polygons)
        self._to = np.concatenate([np.roll(p, -1, axis=0) for p in polygons])
        self._starts = np.cumsum([0] + [len(p) for p in polygons[:-1]])

    def _inside(self, points: np.ndarray) -> np.ndarray:
        """(points, areas) bool, by ray casting: inside = an odd number of edges crossed to the right."""
        (ax, ay), (bx, by) = self._from.T, self._to.T
        px, py = points[:, 0, None], points[:, 1, None]
        spans = (ay > py) != (by > py)          # never true for a horizontal edge
        cross_x = ax + (py - ay) * (bx - ax) / np.where(by == ay, 1.0, by - ay)
        crossed = (spans & (cross_x > px)).astype(int)
        return np.add.reduceat(crossed, self._starts, axis=1) % 2 == 1

    def analyze(self, window: SensorWindow, stage: StageContext | None) -> AnalysisOut:
        # stage is unused: a restricted area is restricted whatever the show is doing
        end = window_end(window)
        if end is None:
            return AnalysisOut([], [])
        here = [(tid, s) for tid, s in sorted(series(window).items())
                if end - s.ts[-1] <= self.max_age_s]
        if not here:
            return AnalysisOut([], [])
        inside = self._inside(np.array([s.xy[-1] for _, s in here]))
        out = []
        for (tid, s), areas in zip(here, inside):
            if not areas.any():
                continue
            x, y = s.xy[-1]
            out.append(CandidateOut(
                type=IncidentType.INTRUSION, conf=round(float(s.conf[-1]), 3),
                ground=(float(x), float(y)), sigma_m=float(s.sigma[-1]),
                track_ids=(tid,), evidence={"area": float(areas.argmax())}))
        return AnalysisOut(candidates=out, activities=[])
