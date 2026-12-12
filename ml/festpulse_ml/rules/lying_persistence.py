"""lying-persistence@1: rule twin of the fallen-person model (DD §8, architecture §12).

A track that has been down (`person_down` box, or a horizontal torso from close-camera
keypoints) without moving for at least `min_down_s`, up to the end of the window.
"""

from __future__ import annotations

import numpy as np

from fp_contracts.ml import AnalysisOut, CandidateOut, IncidentType, SensorWindow, StageContext
from festpulse_ml.rules.tracks import series, trailing_down, window_end


class LyingPersistence:
    name = "lying-persistence"
    version = "1"
    method = "rule"
    incident_types = (IncidentType.FALLEN_PERSON,)
    window_s = 10.0

    def __init__(self, min_down_s: float = 5.0, max_gap_s: float = 1.5, max_drift_m: float = 1.5,
                 around_m: float = 4.0):
        self.min_down_s = min_down_s
        self.max_gap_s = max_gap_s      # missing observations tolerated inside a down run
        self.max_drift_m = max_drift_m  # more movement than this while down = not lying
        self.around_m = around_m        # radius for the motion_around evidence

    def analyze(self, window: SensorWindow, stage: StageContext | None) -> AnalysisOut:
        # stage is unused: context never blocks a fallen person (DD §9.3)
        end = window_end(window)
        if end is None:
            return AnalysisOut([], [])
        tracks = series(window)
        out = []
        for tid, s in sorted(tracks.items()):
            down = trailing_down(s, end, self.max_gap_s)
            if down is None:
                continue
            down_for, drift = down
            if down_for < self.min_down_s or drift > self.max_drift_m:
                continue
            here = s.xy[-1]
            around = [o.speed for t, o in tracks.items()
                      if t != tid and np.linalg.norm(o.mean_xy - here) <= self.around_m]
            span = max(self.window_s - self.min_down_s, 1e-6)
            conf = float(np.mean(s.conf[s.down])) * min(1.0, 0.7 + 0.3 * (down_for - self.min_down_s) / span)
            out.append(CandidateOut(
                type=IncidentType.FALLEN_PERSON, conf=round(conf, 3),
                ground=(float(here[0]), float(here[1])), sigma_m=float(s.sigma[-1]),
                track_ids=(tid,),
                evidence={"down_for_s": round(down_for, 2), "drift_m": round(drift, 2),
                          "motion_around": round(float(np.mean(around)) if around else 0.0, 2)}))
        return AnalysisOut(candidates=out, activities=[])
