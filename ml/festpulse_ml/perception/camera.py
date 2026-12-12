"""Pinhole camera in the site frame, pixel <-> ground (architecture §4 conventions).

Site frame: x east, y north, z up, metres; ground is z = 0. Camera axes follow OpenCV
(x right, y down, z forward); `pose` is the camera-to-site transform.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


def quat_to_matrix(q: tuple[float, float, float, float]) -> np.ndarray:
    """[qx, qy, qz, qw] -> 3x3 rotation matrix (normalised first)."""
    x, y, z, w = np.asarray(q, dtype=float) / np.linalg.norm(q)
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


@dataclass(frozen=True)
class Camera:
    fx: float
    fy: float
    cx: float
    cy: float
    position: tuple[float, float, float]                # site frame, metres
    rotation: tuple[tuple[float, ...], ...]             # 3x3 camera-to-site, rows

    @classmethod
    def from_pose(cls, intrinsics, position, quaternion) -> "Camera":
        """intrinsics: anything with fx, fy, cx, cy (attributes or keys)."""
        get = (lambda k: intrinsics[k]) if isinstance(intrinsics, dict) else (lambda k: getattr(intrinsics, k))
        r = quat_to_matrix(quaternion)
        return cls(float(get("fx")), float(get("fy")), float(get("cx")), float(get("cy")),
                   tuple(float(v) for v in position), tuple(tuple(float(v) for v in row) for row in r))

    @property
    def _r(self) -> np.ndarray:
        return np.asarray(self.rotation)

    @property
    def pitch_deg(self) -> float:
        """Angle of the optical axis below the horizon (90 = looking straight down)."""
        forward = self._r[:, 2]
        return math.degrees(math.asin(max(-1.0, min(1.0, -forward[2]))))

    def ray(self, u: float, v: float) -> np.ndarray:
        """Unit direction in the site frame through pixel (u, v)."""
        d = self._r @ np.array([(u - self.cx) / self.fx, (v - self.cy) / self.fy, 1.0])
        return d / np.linalg.norm(d)

    def elevation_deg(self, u: float, v: float) -> float:
        """Angle of the ray through (u, v) below the horizon; <= 0 never meets the ground."""
        return math.degrees(math.asin(max(-1.0, min(1.0, -self.ray(u, v)[2]))))

    def to_ground(self, u: float, v: float, z: float = 0.0) -> tuple[float, float] | None:
        """Where the ray through (u, v) meets the plane at height z; None above the horizon."""
        d = self.ray(u, v)
        if d[2] >= -1e-6:
            return None
        t = (z - self.position[2]) / d[2]
        return (self.position[0] + t * d[0], self.position[1] + t * d[1])

    def to_pixel(self, xyz) -> tuple[float, float] | None:
        """Site point -> pixel; None behind the camera."""
        p = self._r.T @ (np.asarray(xyz, dtype=float) - np.asarray(self.position))
        if p[2] <= 1e-6:
            return None
        return (self.fx * p[0] / p[2] + self.cx, self.fy * p[1] / p[2] + self.cy)

    def ground_m_per_px(self, u: float, v: float) -> float | None:
        """Ground distance covered by one pixel at (u, v) along the viewing direction."""
        g = self.to_ground(u, v)
        if g is None:
            return None
        rng = math.dist((*g, 0.0), self.position)
        return rng / self.fy / max(math.sin(math.radians(self.elevation_deg(u, v))), 0.05)
