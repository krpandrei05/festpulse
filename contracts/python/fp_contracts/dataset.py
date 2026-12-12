"""Pydantic models for the training-data format (docs/architecture.md section 11).

Layout of one dataset:

    manifest.json
    episodes/{episode_id}/episode.json
    episodes/{episode_id}/cams/{sensor_id}/labels.jsonl      one LabelLine per frame
    episodes/{episode_id}/cams/{sensor_id}/frames/{frame_idx:06d}.jpg
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from fp_contracts.messages import Intrinsics, Point2, Pose

EventType = Literal[
    "fallen_person", "fight", "moshpit_normal", "moshpit_incident", "intrusion",
    "critical_density", "flight_from_point",
]
Posture = Literal["upright", "sitting", "down"]
Activity = Literal[
    "idle", "walking", "dancing", "jumping", "moshing", "fighting", "fallen", "fleeing",
    "waving_for_help",
]
LabelKeypoint = tuple[float, float, Literal[0, 1, 2]]  # u, v, vis: 0 outside, 1 occluded, 2 visible


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class TestHoldout(_Model):
    zones: list[str] = Field(default_factory=list)
    time_of_day: list[str] = Field(default_factory=list)
    camera_height_m: list[tuple[float, float]] = Field(default_factory=list)


class Manifest(_Model):
    label_schema: Literal[1]
    dataset: str
    created: str  # ISO 8601, UTC
    sim_git_sha: str
    generator_config: dict[str, Any]
    classes: list[str]
    keypoint_format: Literal["coco17"]
    splits: dict[str, list[str]]  # "train" | "val" | "test" -> episode ids
    test_holdout: TestHoldout = Field(default_factory=TestHoldout)


class Conditions(_Model):
    time_of_day: str
    stage_lights: bool = False
    lasers: bool = False
    strobe: bool = False
    smoke: float = 0.0
    density_target: float | None = None
    clothing_variant: str | None = None


class EpisodeCamera(_Model):
    sensor_id: str
    kind: str  # "fixed" | "drone" | "tethered"
    modality: Literal["rgb", "thermal"]
    width: int
    height: int
    intrinsics: Intrinsics
    height_m: float
    static_pose: Pose | None = None  # null when the camera moves; labels.jsonl has every pose
    image_every: int | None = None  # only for a camera with its own rate; else the episode's


class Event(_Model):
    type: EventType
    t_start: float
    t_end: float | None = None
    center: Point2 | None = None
    radius_m: float | None = None
    person_ids: list[int] = Field(default_factory=list)
    roles: dict[str, str] = Field(default_factory=dict)


class EpisodeStage(_Model):
    stage_id: str
    drop_times_s: list[float] = Field(default_factory=list)


class Episode(_Model):
    episode_id: str
    kind: Literal["still", "clip"]
    seed: int
    zone: str
    duration_s: float
    fps: float
    image_every: int = 5
    conditions: Conditions
    cameras: list[EpisodeCamera]
    events: list[Event] = Field(default_factory=list)
    stage: EpisodeStage | None = None


class PersonLabel(_Model):
    pid: int  # episode-local, same across cameras and frames
    bbox: tuple[float, float, float, float]  # pixels, x1 y1 x2 y2
    bbox_source: Literal["mask", "bounds"]
    visible_frac: float = Field(ge=0.0, le=1.0)
    ground: Point2  # site frame, metres
    head: Point2 | None = None  # pixels
    posture: Posture
    activity: Activity
    kp: list[LabelKeypoint] | None = Field(default=None, min_length=17, max_length=17)  # COCO-17


class LabelLine(_Model):
    frame_idx: int
    t: float  # seconds from the episode start
    has_image: bool
    pose: Pose
    people: list[PersonLabel]
