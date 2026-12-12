"""Hand-built SensorWindows for rule tests: tracks as functions of time, sampled like the edge.

A track is a function t -> (x, y, cls) in site metres, or None when the person is not seen.
Frames come at `fps` with a fraction `drop` of them missing, as non-priority cameras do.
"""

from __future__ import annotations

import math
from typing import Callable

import numpy as np

from fp_contracts.ml import Box, FrameObs, SensorWindow, TrackObs

Track = Callable[[float], "tuple[float, float, str] | None"]
T0 = 1_765_564_800.0


def make_window(tracks: dict[int, Track], duration_s: float, fps: float = 5.0, drop: float = 0.0,
                seed: int = 0, camera_height_m: float = 65.0) -> SensorWindow:
    rng = np.random.default_rng(seed)
    frames = []
    n = int(round(duration_s * fps))
    for k in range(n + 1):
        t = k / fps
        if 0 < k < n and rng.random() < drop:   # keep the first and last frame
            continue
        obs = []
        for tid, f in tracks.items():
            p = f(t)
            if p is None:
                continue
            x, y, cls = p
            u, v = 640 + 10 * x, 360 + 10 * y
            obs.append(TrackObs(track_id=tid, box=Box(u - 4, v - 8, u + 4, v + 8, 0.8, cls),
                                ground=(x, y), sigma_m=0.8))
        frames.append(FrameObs(ts=T0 + t, frame_id=k, tracks=obs))
    return SensorWindow(sensor_id="cam-test", zone_id="main-front", modality="rgb",
                        camera_height_m=camera_height_m, image_size=(1280, 720), frames=frames)


def standing(x: float, y: float, cls: str = "person") -> Track:
    return lambda t: (x, y, cls)


def walking(x: float, y: float, vx: float, vy: float) -> Track:
    return lambda t: (x + vx * t, y + vy * t, "person")


def falls_at(x: float, y: float, t_fall: float) -> Track:
    """Walks toward (x, y), then lies there from t_fall on."""
    return lambda t: (x - 1.2 * (t_fall - t), y, "person") if t < t_fall else (x, y, "person_down")


def fighting(cx: float, cy: float, phase: float) -> Track:
    """Fast back-and-forth within about a metre: high energy, no travel."""
    return lambda t: (cx + 0.5 * math.sin(2 * math.pi * 1.3 * t + phase),
                      cy + 0.4 * math.cos(2 * math.pi * 1.7 * t + 2 * phase), "person")


def circling(cx: float, cy: float, r: float, angle0: float, speed: float = 2.0) -> Track:
    w = speed / r
    return lambda t: (cx + r * math.cos(angle0 + w * t), cy + r * math.sin(angle0 + w * t), "person")


def bouncing(cx: float, cy: float, angle: float) -> Track:
    """Radial in-and-out moshing: repeated, symmetric, no net travel."""
    def f(t):
        r = 3.0 + 1.5 * math.sin(2 * math.pi * 0.5 * t + angle)
        return cx + r * math.cos(angle), cy + r * math.sin(angle), "person"
    return f


def fleeing(cx: float, cy: float, angle: float, t_start: float, speed: float = 3.0) -> Track:
    def f(t):
        r = 1.0 + speed * max(0.0, t - t_start)
        return cx + r * math.cos(angle), cy + r * math.sin(angle), "person"
    return f
