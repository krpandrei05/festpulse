"""SensorWindows from simulator labels, made to look like edge output (architecture §12).

Temporal models and rule twins train and are evaluated on these: ground-truth people from
labels.jsonl, resampled to the edge's rate (5 fps by default) with random frame drops, and
noise on positions, boxes, classes and detections. Time comes from the labels' `t`, never
from frame counts, so 10 fps and 5 fps exports give the same windows.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from fp_contracts.ml import Box, FrameObs, SensorWindow, TrackObs
from festpulse_ml.data.synth import SynthDataset

EPOCH0 = 1_765_000_000.0          # FrameObs.ts is seconds since epoch; label t is added to this
KP_CONF = {0: 0.0, 1: 0.3, 2: 0.9}  # COCO visibility -> keypoint confidence


@dataclass(frozen=True)
class WindowNoise:
    """Edge-like errors. Defaults are guesses until A7's recordings give measured ones.

    Ground error is split like a tracker's: a bias per track (homography and foot-point
    error, slow) plus a small jitter per frame. Per-frame jitter is what makes still people
    look fast, so the rules are sensitive to it; S11 measures it on real edge output.
    """
    ground_bias_m: float = 0.5      # Gaussian offset per track, constant within a window
    ground_jitter_m: float = 0.1    # Gaussian error on each ground point
    box_jitter: float = 0.05        # Gaussian error on box edges, as a fraction of box size
    miss: float = 0.05              # chance a person is not detected in a frame
    miss_hidden: float = 0.5        # the same when visible_frac < 0.3
    class_flip: float = 0.02        # person <-> person_down confusion
    conf: tuple[float, float] = (0.5, 0.95)

    @staticmethod
    def none() -> "WindowNoise":
        return WindowNoise(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, (0.9, 0.9))


def label_windows(ds: SynthDataset, episode_id: str, sensor_id: str, window_s: float,
                  step_s: float, fps: float = 5.0, drop: float = 0.2,
                  noise: WindowNoise = WindowNoise(), seed: int = 0,
                  keypoints: bool = False) -> list[SensorWindow]:
    """Windows ending every step_s, each covering (t_end - window_s, t_end].

    Frames sit on a 1/fps grid counted back from t_end; each takes the label line nearest
    in time (within half a period). A fraction `drop` of frames is removed, never the newest.
    """
    ep = ds.episode(episode_id)
    cam = next(c for c in ep.cameras if c.sensor_id == sensor_id)
    lines = ds.labels(episode_id, sensor_id)
    if not lines:
        return []
    t = np.array([line.t for line in lines])
    rng = np.random.default_rng(seed)
    period = 1.0 / fps
    n_frames = int(np.floor(window_s / period + 1e-9))
    windows = []
    for t_end in np.arange(t[0] + window_s, t[-1] + 1e-9, step_s):
        frames = []
        bias = {}                                             # per track, fixed in this window
        for k in range(n_frames - 1, -1, -1):                 # oldest first
            tau = t_end - k * period
            i = int(np.argmin(np.abs(t - tau)))
            if abs(t[i] - tau) > period / 2 + 1e-9:
                continue
            if k > 0 and rng.random() < drop:
                continue
            frames.append(_frame(lines[i], cam.width, cam.height, noise, rng, keypoints, bias))
        windows.append(SensorWindow(sensor_id=sensor_id, zone_id=ep.zone, modality=cam.modality,
                                    camera_height_m=cam.height_m,
                                    image_size=(cam.width, cam.height), frames=frames))
    return windows


def _frame(line, width: int, height: int, noise: WindowNoise, rng: np.random.Generator,
           keypoints: bool, bias: dict[int, np.ndarray]) -> FrameObs:
    tracks = []
    for p in line.people:
        miss = noise.miss_hidden if p.visible_frac < 0.3 else noise.miss
        if miss and rng.random() < miss:
            continue
        down = p.posture == "down"
        if noise.class_flip and rng.random() < noise.class_flip:
            down = not down
        x1, y1, x2, y2 = p.bbox
        if noise.box_jitter:
            w, h = x2 - x1, y2 - y1
            x1, x2 = x1 + rng.normal(0, noise.box_jitter * w), x2 + rng.normal(0, noise.box_jitter * w)
            y1, y2 = y1 + rng.normal(0, noise.box_jitter * h), y2 + rng.normal(0, noise.box_jitter * h)
        x1, x2 = sorted((min(max(x1, 0.0), width), min(max(x2, 0.0), width)))
        y1, y2 = sorted((min(max(y1, 0.0), height), min(max(y2, 0.0), height)))
        if p.pid not in bias:
            bias[p.pid] = rng.normal(0, noise.ground_bias_m, 2) if noise.ground_bias_m else np.zeros(2)
        gx, gy = np.asarray(p.ground) + bias[p.pid]
        if noise.ground_jitter_m:
            gx, gy = gx + rng.normal(0, noise.ground_jitter_m), gy + rng.normal(0, noise.ground_jitter_m)
        lo, hi = noise.conf
        kp = None
        if keypoints and p.kp is not None:
            kp = np.array([[u, v, KP_CONF[vis]] for u, v, vis in p.kp], dtype=np.float32)
        tracks.append(TrackObs(
            track_id=p.pid,
            box=Box(float(x1), float(y1), float(x2), float(y2),
                    conf=float(lo if lo == hi else rng.uniform(lo, hi)),
                    cls="person_down" if down else "person"),
            ground=(float(gx), float(gy)), sigma_m=max(float(np.hypot(noise.ground_bias_m, noise.ground_jitter_m)), 0.1), keypoints=kp))
    return FrameObs(ts=EPOCH0 + line.t, frame_id=line.frame_idx, tracks=tracks)
