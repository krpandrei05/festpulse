"""The ML interfaces of docs/architecture.md section 12 import and compose."""

import numpy as np

from fp_contracts.ml import (
    AnalysisOut,
    Box,
    CandidateOut,
    FrameObs,
    IncidentType,
    SensorAnalyzer,
    SensorWindow,
    StageContext,
    TrackObs,
)


class AlwaysFallen:
    """Minimal SensorAnalyzer, the shape a rule twin has."""

    name = "always-fallen"
    version = "0"
    method = "rule"
    incident_types = (IncidentType.FALLEN_PERSON,)
    window_s = 10.0

    def analyze(self, window: SensorWindow, stage: StageContext | None) -> AnalysisOut:
        track = window.frames[-1].tracks[0]
        return AnalysisOut(
            candidates=[CandidateOut(IncidentType.FALLEN_PERSON, 0.9, track.ground, track.sigma_m,
                                     (track.track_id,), {"down_for_s": 6.0})],
            activities=[],
        )


def test_an_analyzer_runs_on_a_sensor_window() -> None:
    track = TrackObs(412, Box(611.0, 402.5, 634.0, 470.0, 0.83, "person_down"), (312.4, 188.2), 0.9,
                     keypoints=np.zeros((17, 3), dtype=np.float32))
    window = SensorWindow("cam-foh-1", "main-front", "rgb", 12.0, (1280, 720),
                          frames=[FrameObs(1765564818.0, 18234, [track])])
    analyzer: SensorAnalyzer = AlwaysFallen()

    out = analyzer.analyze(window, None)

    assert out.candidates[0].type == "fallen_person"
    assert out.candidates[0].track_ids == (412,)
