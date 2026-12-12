"""Pydantic models for every MQTT message kind (docs/architecture.md section 7).

Conventions (section 4): JSON, snake_case, every payload carries "v" and "ts"
(Unix epoch milliseconds). Consumers ignore unknown fields, so every model uses
extra="ignore" and adding an optional field is not a breaking change. Closed
value sets defined in the architecture are Literals, so a typo is an error.

MESSAGES maps each kind to its model; the kind is also the file name of its
golden example in contracts/examples/.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Point2 = tuple[float, float]  # site frame [x, y] metres, or geo [lat, lon]
Point3 = tuple[float, float, float]  # site frame [x, y, z] metres
Quaternion = tuple[float, float, float, float]  # [qx, qy, qz, qw]
Keypoint = tuple[float, float, float]  # [u, v, conf], pixels

Role = Literal[
    "control", "pilot", "medic", "security", "steward", "fire",
    "lost_children", "staff", "announcer", "stage_manager",
]
IncidentType = Literal["intrusion", "critical_density", "fallen_person", "fight", "smoke_fire"]
Level = Literal["critical", "attention", "info"]
IncidentState = Literal[
    "detected", "confirmed", "dispatched", "acknowledged", "en_route",
    "on_scene", "resolved", "handed_over", "dismissed",
]
AssignmentState = Literal[
    "dispatched", "acknowledged", "en_route", "on_scene", "resolved", "handed_over",
]
Readiness = Literal["normal", "elevated", "maximum"]
Method = Literal["rule", "model"]
DroneFlightState = Literal[
    "landed", "charging", "taking_off", "flying", "hovering", "returning", "landing", "lost",
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Message(_Model):
    v: Literal[1]
    ts: int  # Unix epoch milliseconds, UTC


# --- 7.3 Common objects ----------------------------------------------------


class Actor(_Model):
    role: Role | Literal["system"]
    team_id: str | None = None
    user: str | None = None


class Location(_Model):
    ground: Point2
    sigma_m: float
    geo: Point2 | None = None
    landmark: str | None = None


class Intrinsics(_Model):
    fx: float
    fy: float
    cx: float
    cy: float


class Pose(_Model):
    """Camera-to-site transform, OpenCV camera axes (section 4)."""

    position: Point3
    rotation: Quaternion


class Track(_Model):
    id: int
    cls: Literal["person", "person_down"]
    conf: float
    bbox: tuple[float, float, float, float]  # pixels, x1 y1 x2 y2
    ground: Point2 | None = None
    sigma_m: float | None = None
    kp: list[Keypoint] | None = Field(default=None, min_length=17, max_length=17)  # COCO-17


# --- dev/: links to hardware (sections 7.2, 7.4, 7.8) ----------------------


class FrameHeader(Message):
    """JSON header of the binary frame envelope (section 7.4)."""

    sensor_id: str
    frame_id: int
    modality: Literal["rgb", "thermal"]
    width: int
    height: int
    intrinsics: Intrinsics
    pose: Pose
    detections: list[Track] | None = None  # view only: the edge's boxes for overlay


class CamRate(Message):
    fps: float


class DroneTelemetry(Message):
    drone_id: str
    position: Point3
    heading_deg: float
    speed_mps: float
    battery_pct: float
    state: DroneFlightState
    tethered: bool
    beacon: bool
    camera_ok: bool
    last_cmd_id: str | None = None


class DroneCommand(Message):
    cmd_id: str
    cmd: Literal["takeoff", "follow_path", "goto", "hover", "beacon", "rtb", "land"]
    args: dict[str, Any] = Field(default_factory=dict)


class StageTimecode(Message):
    set_id: str | None = None
    track_id: str | None = None
    position_s: float
    playing: bool


class PhoneGps(Message):
    ground: Point2
    geo: Point2
    accuracy_m: float


# --- 7.5 Edge -> central ---------------------------------------------------


class FrameTracks(Message):
    sensor_id: str
    zone: str
    frame_id: int
    model: str
    camera_height_m: float
    footprint: list[Point2]  # visible ground within the zone
    tracks: list[Track]
    cell_counts: list[tuple[int, int, int]] | None = None  # [i, j, count]


class Candidate(Message):
    candidate_id: str
    sensor_id: str
    zone: str
    type: IncidentType
    conf: float
    ground: Point2
    sigma_m: float
    track_ids: list[int]
    analyzer: str
    method: Method
    evidence: dict[str, float]


class SensorStatus(Message):
    sensor_id: str
    state: str  # values not fixed in section 7.5 yet
    fps_in: float
    fps_out: float
    infer_ms_p50: float
    infer_ms_p95: float
    tracks: int
    model: str


# --- 7.6 Central -> apps ---------------------------------------------------


class DensityMap(Message):
    zone: str
    origin: Point2
    cell_m: float
    cols: int
    rows: int
    density: str  # base64 uint8, row-major, people/m2 x 20, 255 = unobserved
    level: Level | None = None
    max_density: float
    people_estimate: int


class People(Message):
    zone: str
    points: list[tuple[int, int]]  # [x, y] in decimetres


class ActivityItem(_Model):
    kind: Literal["moshpit"]
    state: Literal["normal", "incident"]
    conf: float
    center: Point2
    radius_m: float
    sensor_id: str


class Activity(Message):
    zone: str
    items: list[ActivityItem]


class IncidentSource(_Model):
    sensor_id: str
    candidate_id: str
    conf: float
    method: Method


class IncidentContext(_Model):
    stage_id: str
    readiness: Readiness
    since_drop_s: float | None = None


class TimelineEntry(_Model):
    state: IncidentState
    ts: int
    actor: Actor


class Assignment(_Model):
    team_id: str
    state: AssignmentState
    eta_s: float | None = None


class ProposedAction(_Model):
    action_id: str
    kind: str  # action id from config/procedures.yaml
    role: Role
    text: str
    state: Literal["proposed", "done", "declined"]


class Escalation(_Model):
    """Section 10."""

    state: Literal["open", "closed"]
    roles: list[Role]
    zones: list[str]
    requested_by: Actor
    ts: int


class ClipRef(_Model):
    clip_id: str
    sensor_id: str
    delete_after: int  # Unix epoch milliseconds


class Incident(Message):
    incident_id: str
    zone: str
    type: IncidentType
    level: Level
    state: IncidentState
    raised_by: Literal["two_sources", "persistence"]
    location: Location
    sources: list[IncidentSource]
    context: IncidentContext | None = None
    timeline: list[TimelineEntry]
    assignments: list[Assignment]
    actions: list[ProposedAction]
    missions: list[str]
    escalation: Escalation | None = None
    clips: list[ClipRef]


class Alert(Message):
    alert_id: str
    incident_id: str
    zone: str
    role: Role
    level: Level
    title: str
    location: Location
    kind: Literal["new", "update", "reinforcement", "reminder"]


class Command(Message):
    request_id: str
    client_id: str
    incident_id: str
    cmd: Literal[
        "confirm", "dismiss", "dispatch", "ack", "en_route", "on_scene", "resolve",
        "handover", "action_done", "action_declined", "request_reinforcement",
        "accept_reinforcement",
    ]
    args: dict[str, Any] = Field(default_factory=dict)
    actor: Actor


class MissionRequest(Message):
    request_id: str
    incident_id: str
    zone: str
    kind: Literal["verify", "beacon"]
    target: Point2
    priority: Literal["critical", "attention"]


class ZoneOwner(Message):
    node_id: str


class SensorRate(Message):
    fps: float
    reason: str


class ViewRequest(Message):
    client_id: str
    lease_s: float
    fps: float


class ClipRequest(Message):
    clip_id: str
    t_start: int  # Unix epoch milliseconds
    t_end: int
    upload_url: str
    purpose: str


class Dispatch(Message):
    team_id: str
    incident_id: str
    target: Location
    route: list[Point2]
    route_geo: list[Point2]
    eta_s: float
    beacon_drone: str | None = None


class TeamPosition(Message):
    ground: Point2
    accuracy_m: float


class NodeStatus(Message):
    node_id: str
    kind: str
    state: Literal["online", "offline"]
    zones: list[str]


class ClientError(Message):
    request_id: str
    error: str


# --- 7.8 Stage, drones, missions ------------------------------------------


class Forecast(_Model):
    surge_to_stage: bool
    mass_exit_in_s: float | None = None


class StageContext(Message):
    stage_id: str
    set_id: str | None = None
    track_id: str | None = None
    position_s: float
    bpm: float | None = None
    energy: float
    phase: Literal["intro", "build_up", "drop", "breakdown", "break", "off"]
    time_to_drop_s: float | None = None
    since_drop_s: float | None = None
    readiness: Readiness
    front_zones: list[str]
    forecast: Forecast


class StageCue(Message):
    stage_id: str
    type: Literal["build_up", "drop", "breakdown", "call"]
    label: str
    track_id: str | None = None


class DroneState(DroneTelemetry):
    mode: Literal[
        "patrol", "standby", "mission", "replacing", "returning", "charging", "idle", "lost",
    ]
    mission_id: str | None = None
    sector_routes: list[str]
    bingo_pct: float
    endurance_s: float


class Mission(Message):
    mission_id: str
    kind: Literal["patrol", "standby", "verify", "beacon", "replace"]
    incident_id: str | None = None
    zone: str | None = None
    drone_id: str
    target: Point2 | None = None
    alt_m: float
    path: list[Point3]
    eta_s: float | None = None
    needs_approval: bool
    state: Literal["proposed", "approved", "rejected", "active", "done", "aborted"]
    approved_by: Actor | None = None
    replaces: str | None = None


class MissionDecision(Message):
    mission_id: str
    decision: Literal["approve", "reject"]
    actor: Actor


class CoveragePatrol(Message):
    plan_k: int
    assignments: dict[str, list[str]]  # drone id -> patrol route ids
    gaps: list[str]  # zone ids


# --- sim/ and demo/ (sections 6.1, 6.8) ------------------------------------


class TruthPeople(Message):
    people: list[Point2]


class TruthScenario(Message):
    scenario: str
    zone: str
    phase: Literal["start", "end"]
    true_positions: list[Point2]


class DemoError(Message):
    """Section 6.8 lists no "v"/"ts"; they are added per the section 4 rule."""

    median_m: float | None = None
    p90_m: float | None = None
    matched: int
    incident_errors: dict[str, float]


MESSAGES: dict[str, type[Message]] = {
    "frame_header": FrameHeader,
    "cam_rate": CamRate,
    "drone_telemetry": DroneTelemetry,
    "drone_command": DroneCommand,
    "stage_timecode": StageTimecode,
    "phone_gps": PhoneGps,
    "frame_tracks": FrameTracks,
    "candidate": Candidate,
    "sensor_status": SensorStatus,
    "density_map": DensityMap,
    "people": People,
    "activity": Activity,
    "incident": Incident,
    "alert": Alert,
    "command": Command,
    "mission_request": MissionRequest,
    "zone_owner": ZoneOwner,
    "sensor_rate": SensorRate,
    "view_request": ViewRequest,
    "clip_request": ClipRequest,
    "dispatch": Dispatch,
    "team_position": TeamPosition,
    "node_status": NodeStatus,
    "client_error": ClientError,
    "stage_context": StageContext,
    "stage_cue": StageCue,
    "drone_state": DroneState,
    "mission": Mission,
    "mission_decision": MissionDecision,
    "coverage_patrol": CoveragePatrol,
    "truth_people": TruthPeople,
    "truth_scenario": TruthScenario,
    "demo_error": DemoError,
}
