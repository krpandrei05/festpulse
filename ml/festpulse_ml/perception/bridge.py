"""Image -> FrameObs: the perception half of the edge (architecture §6.2), as pure modules.

    detector (boxes) -> Tracker (ByteTrack) -> posture (person_down from box shape)
                     -> project (ground point and sigma) -> FrameObs

The detector is anything that returns `Box`es for an image (`UltralyticsDetector` here;
the edge may call the inference service instead). `Perception` keeps one tracker, so use
one per sensor. Track ids come from Ultralytics' process-wide counter, which a new
tracker resets: run one sensor per process (as the edge does, ADR-0004).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Callable, Sequence

import numpy as np
from fp_contracts.ml import Box, FrameObs, TrackObs

from festpulse_ml.perception.camera import Camera
from festpulse_ml.perception.posture import PostureRule

FEET_SIGMA_M = 0.3                 # feet-point error (architecture §6.2)
PIXEL_ERROR = 2.0                  # box-edge error in pixels, turned into metres on the ground
STEEP_PITCH_DEG = 60.5             # above this camera pitch, project the box centre (60 deg itself is not steeper)


def project(box: Box, camera: Camera) -> tuple[tuple[float, float] | None, float]:
    """Ground point and sigma_m of a box: the feet point (bottom centre), or the box centre
    when the camera looks down more steeply than 60 degrees or the person is down."""
    u = (box.x1 + box.x2) / 2
    centre = box.cls == "person_down" or camera.pitch_deg > STEEP_PITCH_DEG
    v = (box.y1 + box.y2) / 2 if centre else box.y2
    ground = camera.to_ground(u, v)
    if ground is None:
        return None, 0.0
    m_per_px = camera.ground_m_per_px(u, v) or 0.0
    return (round(float(ground[0]), 2), round(float(ground[1]), 2)), round(float(FEET_SIGMA_M + PIXEL_ERROR * m_per_px), 2)


@dataclass
class _Dets:
    """The Results-like object Ultralytics' BYTETracker reads."""
    xyxy: np.ndarray
    conf: np.ndarray
    cls: np.ndarray

    @property
    def xywh(self) -> np.ndarray:
        x1, y1, x2, y2 = self.xyxy.T
        return np.stack([(x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1], axis=1)

    def __len__(self) -> int:
        return len(self.conf)

    def __getitem__(self, idx) -> "_Dets":
        return _Dets(self.xyxy[idx], self.conf[idx], self.cls[idx])


class Tracker:
    """ByteTrack over boxes. track_buffer is in frames (30 = 6 s at 5 fps).

    match 0.9 (Ultralytics' default is 0.8) keeps fast, small people on one track: a fighter
    10 px wide moving 7 px a frame overlaps his last box very little, and at 0.8 one fight
    became 14 tracks in 8 s (too short for asym-motion); at 0.9, 4 tracks.
    """

    def __init__(self, high: float = 0.25, low: float = 0.1, new: float = 0.25,
                 buffer: int = 30, match: float = 0.9):
        from ultralytics.trackers.byte_tracker import BYTETracker
        self._t = BYTETracker(SimpleNamespace(
            track_high_thresh=high, track_low_thresh=low, new_track_thresh=new,
            track_buffer=buffer, match_thresh=match, fuse_score=True))

    def update(self, boxes: Sequence[Box]) -> list[tuple[int, Box]]:
        """(track_id, detection) for every confirmed track matched in this frame.

        The box is the detection itself, not ByteTrack's Kalman-filtered box: the filter is
        only for matching ids. Its smoothing lags fast back-and-forth motion and halved a
        fighter's measured speed (0.93 m/s against 1.45 m/s from the detections), so
        asym-motion never saw the fight."""
        dets = _Dets(np.array([[b.x1, b.y1, b.x2, b.y2] for b in boxes], dtype=np.float32).reshape(-1, 4),
                     np.array([b.conf for b in boxes], dtype=np.float32),
                     np.zeros(len(boxes), dtype=np.float32))
        out = []
        for row in self._t.update(dets):
            tid, idx = row[4], row[7]
            out.append((int(tid), boxes[int(idx)]))
        return out


def default_device() -> str:
    """cuda when a CUDA GPU is usable, else cpu."""
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


class UltralyticsDetector:
    """Local detector: an Ultralytics model on one image (the demo's LocalDetector)."""

    def __init__(self, weights: str, imgsz: int = 640, conf: float = 0.1, device: str = "auto",
                 max_det: int = 1000):
        """max_det: boxes kept per image; a dense drone frame has ~10,000 people (fp-synth-v3)."""
        if device == "auto":
            device = default_device()
        from ultralytics import YOLO
        self.model, self.imgsz, self.conf, self.device = YOLO(weights), imgsz, conf, device
        self.max_det = max_det

    def __call__(self, image) -> list[Box]:
        r = self.model.predict(image, imgsz=self.imgsz, conf=self.conf, max_det=self.max_det,
                               device=self.device, verbose=False)[0]
        return [Box(*map(float, b), conf=float(c), cls=self.model.names[int(k)])
                for b, c, k in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist())]


@dataclass
class Perception:
    """One sensor's image -> FrameObs. `camera` may change per frame (drones).

    down_after_upright: a track is `person_down` only once it has been seen upright before
    (a fall is a transition). By day, long shadows are detected as people lying down from
    their first frame on; a real fall starts from someone standing. The cost: a person
    already lying when the track starts is never marked down by this sensor. A fall changes
    the box so much that the tracker often starts a new id: a new lying track inherits
    "seen upright" from an upright track lost within handover_s and handover_m of it (a
    shadow cannot: its person is still standing next to it, still tracked).
    """
    detector: Callable[[object], list[Box]]
    posture: PostureRule | None = field(default_factory=PostureRule)   # None: trust the detector's cls
    tracker: Tracker = field(default_factory=Tracker)
    down_after_upright: bool = True
    handover_s: float = 2.0
    handover_m: float = 1.5
    _upright: set = field(default_factory=set)
    _last_upright: dict = field(default_factory=dict)      # tid -> (ts, ground)

    def observe(self, image, ts: float, frame_id: int, camera: Camera) -> FrameObs:
        tracks = []
        boxes = self.detector(image)
        seen = (self.tracker.update(boxes, camera, ts) if getattr(self.tracker, "needs_camera", False)
                else self.tracker.update(boxes))
        present = {tid for tid, _ in seen}
        for tid, box in seen:
            if self.posture is not None and box.cls == "person":
                down = self.posture.is_down((box.x1, box.y1, box.x2, box.y2), camera)
                box = Box(box.x1, box.y1, box.x2, box.y2, box.conf, "person_down" if down else "person")
            if self.down_after_upright:
                if box.cls != "person_down":
                    self._upright.add(tid)
                elif tid not in self._upright and not self._handover(tid, box, camera, ts, present):
                    box = Box(box.x1, box.y1, box.x2, box.y2, box.conf, "person")
            ground, sigma = project(box, camera)
            tracks.append(TrackObs(tid, box, ground, sigma))
            if self.down_after_upright and box.cls != "person_down" and ground is not None:
                self._last_upright[tid] = (ts, ground)
        if self.down_after_upright:
            self._last_upright = {t: v for t, v in self._last_upright.items() if ts - v[0] <= self.handover_s}
        return FrameObs(ts=ts, frame_id=frame_id, tracks=tracks)

    def _handover(self, tid: int, box: Box, camera: Camera, ts: float, present: set) -> bool:
        """A lost upright track near this new lying one: the same person, fallen."""
        ground, _ = project(box, camera)
        if ground is None:
            return False
        for other, (t, g) in self._last_upright.items():
            if other not in present and ts - t <= self.handover_s and math.dist(g, ground) <= self.handover_m:
                self._upright.add(tid)
                return True
        return False


def episode_camera(cam, pose) -> Camera:
    """Camera of a §11 dataset camera at one label line's pose."""
    return Camera.from_pose(cam.intrinsics, pose.position, pose.rotation)


def ground_error_m(obs: FrameObs, people) -> list[float]:
    """For each track, distance to the nearest labelled person (for checks on fp-synth)."""
    out = []
    for t in obs.tracks:
        if t.ground is not None and people:
            out.append(min(math.dist(t.ground, p.ground) for p in people))
    return out
