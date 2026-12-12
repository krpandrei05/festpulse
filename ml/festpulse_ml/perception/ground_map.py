"""Ground map from tracks: a stand-in for central's fusion step (architecture §6.4, item 2).

Until services/central builds the ground map, the runner builds one per zone so that zone
analyzers (density-threshold) can run. Same rules, simplified to what the demo needs:
- a grid of `cell_m` cells over the area the cameras see (`footprint_bounds`);
- density = people per m² per cell, then the 3 x 3 mean ("3x3 smoothed for thresholds");
  cells no camera sees are NaN (unobserved), and stay NaN after smoothing;
- each cell takes its people from the best covering sensor (smallest median sigma), so a
  person seen by two cameras is not counted twice;
- velocity per cell = mean velocity of its tracks over the last `velocity_s` (NaN if none).
"""

from __future__ import annotations

import math
from typing import Mapping, Sequence

import numpy as np
from fp_contracts.ml import FrameObs, GroundGrid

from festpulse_ml.perception.camera import Camera


def footprint_bounds(cameras: Sequence[tuple[Camera, int, int]], max_range_m: float = 60.0,
                     step_px: int = 40) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) of the ground the cameras see, up to max_range_m from each camera."""
    xs, ys = [], []
    for cam, w, h in cameras:
        for v in range(0, h + 1, step_px):
            for u in range(0, w + 1, step_px):
                g = cam.to_ground(u, v)
                if g and math.dist(g, cam.position[:2]) <= max_range_m:
                    xs.append(g[0]), ys.append(g[1])
    if not xs:
        raise ValueError("no camera sees the ground")
    return min(xs), min(ys), max(xs), max(ys)


class GroundMapper:
    def __init__(self, zone_id: str, bounds: tuple[float, float, float, float], cell_m: float = 2.0,
                 velocity_s: float = 1.0):
        x0, y0, x1, y1 = bounds
        self.zone_id, self.cell_m, self.velocity_s = zone_id, cell_m, velocity_s
        self.origin = (math.floor(x0 / cell_m) * cell_m, math.floor(y0 / cell_m) * cell_m)
        self.cols = max(1, math.ceil((x1 - self.origin[0]) / cell_m))
        self.rows = max(1, math.ceil((y1 - self.origin[1]) / cell_m))

    def centres(self) -> np.ndarray:
        """(rows, cols, 2) cell centres in the site frame."""
        c = self.origin[0] + (np.arange(self.cols) + 0.5) * self.cell_m
        r = self.origin[1] + (np.arange(self.rows) + 0.5) * self.cell_m
        return np.stack(np.meshgrid(c, r), axis=-1)

    def coverage(self, cam: Camera, w: int, h: int) -> np.ndarray:
        """Cells whose centre is inside the camera's image."""
        centres = self.centres().reshape(-1, 2)
        pts = np.column_stack([centres, np.zeros(len(centres))]) - np.asarray(cam.position)
        cam_pts = pts @ np.asarray(cam.rotation)                   # site -> camera axes
        z = cam_pts[:, 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            u = cam.fx * cam_pts[:, 0] / z + cam.cx
            v = cam.fy * cam_pts[:, 1] / z + cam.cy
        ok = (z > 1e-6) & (u >= 0) & (u < w) & (v >= 0) & (v < h)
        return ok.reshape(self.rows, self.cols)

    def _cell(self, x: float, y: float) -> tuple[int, int] | None:
        c = int((x - self.origin[0]) // self.cell_m)
        r = int((y - self.origin[1]) // self.cell_m)
        return (r, c) if 0 <= r < self.rows and 0 <= c < self.cols else None

    def grid(self, ts: float, frames: Mapping[str, Sequence[FrameObs]],
             coverage: Mapping[str, np.ndarray]) -> GroundGrid:
        """frames: per sensor, oldest first (the newest is the current view). A sensor without
        coverage (no pose yet) is left out."""
        frames = {s: fs for s, fs in frames.items() if s in coverage}
        sigma = {s: float(np.median([t.sigma_m for t in fs[-1].tracks])) if fs and fs[-1].tracks else math.inf
                 for s, fs in frames.items()}
        owner = np.full((self.rows, self.cols), "", dtype=object)
        for s in sorted(frames, key=lambda s: sigma[s], reverse=True):   # best sensor wins last
            owner[coverage[s]] = s
        counts = np.zeros((self.rows, self.cols))
        vsum = np.zeros((self.rows, self.cols, 2))
        vn = np.zeros((self.rows, self.cols))
        for s, fs in frames.items():
            if not fs:
                continue
            now = fs[-1]
            past = next((f for f in reversed(fs) if now.ts - f.ts >= self.velocity_s), None)
            before = {t.track_id: t.ground for t in past.tracks if t.ground} if past else {}
            for t in now.tracks:
                if t.ground is None:
                    continue
                cell = self._cell(*t.ground)
                if cell is None or owner[cell] != s:
                    continue
                counts[cell] += 1
                if t.track_id in before:
                    dt = now.ts - past.ts
                    vsum[cell] += np.subtract(t.ground, before[t.track_id]) / dt
                    vn[cell] += 1
        observed = owner != ""
        raw = np.where(observed, counts / self.cell_m ** 2, np.nan)
        density = _mean3x3(raw)
        density[~observed] = np.nan
        velocity = np.where((vn > 0)[..., None], vsum / np.maximum(vn, 1)[..., None], np.nan)
        return GroundGrid(self.zone_id, ts, self.origin, self.cell_m, density.astype(np.float32),
                          velocity.astype(np.float32))


def _mean3x3(a: np.ndarray) -> np.ndarray:
    """Mean over each cell's observed 3 x 3 neighbourhood (NaN cells do not count)."""
    ok = np.isfinite(a)
    p = np.pad(np.where(ok, a, 0.0), 1)
    n = np.pad(ok.astype(float), 1)
    s = sum(p[1 + dr:p.shape[0] - 1 + dr, 1 + dc:p.shape[1] - 1 + dc] for dr in (-1, 0, 1) for dc in (-1, 0, 1))
    k = sum(n[1 + dr:n.shape[0] - 1 + dr, 1 + dc:n.shape[1] - 1 + dc] for dr in (-1, 0, 1) for dc in (-1, 0, 1))
    return np.where(k > 0, s / np.maximum(k, 1), np.nan)
