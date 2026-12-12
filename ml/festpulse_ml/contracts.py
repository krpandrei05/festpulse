"""Shared ML types (docs/architecture.md §12).

They belong to `fp_contracts.ml` (ticket A2, #2). Until that package exists, the same
dataclasses are defined here with identical fields; delete the fallback once A2 is merged.
"""

from __future__ import annotations

try:
    from fp_contracts.ml import Cue, CueDetector, TrackAnalysis
except ImportError:  # until A2 (#2) is merged
    from dataclasses import dataclass, field
    from typing import Protocol

    import numpy as np

    @dataclass(frozen=True)
    class Cue:
        t_s: float
        type: str                      # "build_up" | "drop" | "breakdown" | "call"
        label: str = ""

    @dataclass(frozen=True)
    class TrackAnalysis:
        track_id: str
        duration_s: float
        bpm: float
        cues: list[Cue]
        energy: np.ndarray = field(repr=False)  # one value per 0.1 s, 0..1

    class CueDetector(Protocol):
        name: str
        version: str

        def analyze_track(self, audio: np.ndarray, sample_rate: int) -> TrackAnalysis: ...

__all__ = ["Cue", "CueDetector", "TrackAnalysis"]
