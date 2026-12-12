"""ML interfaces between ML (S) and services (A): docs/architecture.md section 12, verbatim."""

from dataclasses import dataclass
from enum import Enum
from typing import Protocol, Sequence
import numpy as np

class IncidentType(str, Enum):
    INTRUSION = "intrusion"; CRITICAL_DENSITY = "critical_density"
    FALLEN_PERSON = "fallen_person"; FIGHT = "fight"; SMOKE_FIRE = "smoke_fire"

@dataclass(frozen=True)
class Box:
    x1: float; y1: float; x2: float; y2: float    # pixels
    conf: float
    cls: str                                       # "person" | "person_down"

@dataclass(frozen=True)
class TrackObs:
    track_id: int
    box: Box
    ground: tuple[float, float] | None             # site frame, metres
    sigma_m: float
    keypoints: np.ndarray | None = None            # (17, 3): u, v, conf (COCO-17)

@dataclass(frozen=True)
class FrameObs:
    ts: float                                      # seconds since epoch
    frame_id: int
    tracks: Sequence[TrackObs]

@dataclass(frozen=True)
class SensorWindow:
    sensor_id: str
    zone_id: str
    modality: str                                  # "rgb" | "thermal"
    camera_height_m: float
    image_size: tuple[int, int]                    # (width, height)
    frames: Sequence[FrameObs]                     # oldest first, spans <= analyzer.window_s

@dataclass(frozen=True)
class GroundGrid:
    zone_id: str
    ts: float
    origin: tuple[float, float]
    cell_m: float
    density: np.ndarray                            # (rows, cols) float32 people/m², NaN = unobserved
    velocity: np.ndarray | None                    # (rows, cols, 2) m/s, NaN = unknown

@dataclass(frozen=True)
class StageContext:
    stage_id: str
    readiness: str                                 # "normal" | "elevated" | "maximum"
    phase: str
    time_to_drop_s: float | None
    since_drop_s: float | None
    energy: float                                  # 0..1
    bpm: float | None

@dataclass(frozen=True)
class CandidateOut:
    type: IncidentType
    conf: float                                    # 0..1, calibrated on val
    ground: tuple[float, float]
    sigma_m: float
    track_ids: tuple[int, ...]
    evidence: dict[str, float]

@dataclass(frozen=True)
class ActivityOut:
    kind: str                                      # "moshpit"
    state: str                                     # "normal" | "incident"
    conf: float
    center: tuple[float, float]
    radius_m: float

@dataclass(frozen=True)
class AnalysisOut:
    candidates: list[CandidateOut]
    activities: list[ActivityOut]

class SensorAnalyzer(Protocol):
    """One sensor's tracks over time -> candidates. Can be hosted at the edge or the centre."""
    name: str; version: str
    method: str                                    # "rule" | "model"
    incident_types: tuple[IncidentType, ...]
    window_s: float
    def analyze(self, window: SensorWindow, stage: StageContext | None) -> AnalysisOut: ...

class ZoneAnalyzer(Protocol):
    """A zone's ground map over time -> candidates (critical density, turbulence, counter-flow)."""
    name: str; version: str; method: str
    window_s: float
    def analyze(self, history: Sequence[GroundGrid], stage: StageContext | None) -> list[CandidateOut]: ...

class CrowdCounter(Protocol):
    name: str; version: str
    def density_map(self, image: np.ndarray) -> np.ndarray: ...   # (h, w) float32, sum = people count

@dataclass(frozen=True)
class Cue:
    t_s: float
    type: str                                      # "build_up" | "drop" | "breakdown" | "call"
    label: str = ""

@dataclass(frozen=True)
class TrackAnalysis:
    track_id: str; duration_s: float; bpm: float
    cues: list[Cue]
    energy: np.ndarray                             # one value per 0.1 s, 0..1

class CueDetector(Protocol):
    name: str; version: str
    def analyze_track(self, audio: np.ndarray, sample_rate: int) -> TrackAnalysis: ...
