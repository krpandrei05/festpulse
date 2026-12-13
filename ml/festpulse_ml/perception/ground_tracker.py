"""Tracking on the ground map instead of image overlap.

ByteTrack matches boxes by overlap. Over a dense crowd, the boxes of people standing one
behind the other overlap a lot (even from a drone at -50°), so ids jump between neighbours,
and a track that jumps looks like someone moving fast on the spot: a fight, or a pit. On
the ground, the same people are 0.5-1 m apart while one person's point moves a few cm
between frames (2 px of jitter from 14 m), so nearest-point matching keeps them apart.

Each track keeps a position and a velocity (alpha-beta filter). Every frame, predicted
positions are matched to the detections' ground points one to one, by distance, within
`gate_m + max_speed x dt`; a match updates the track, a miss ages it, a detection left
over starts a new track, reported once it has been seen `confirm` times. The box handed
on is the detection itself.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from fp_contracts.ml import Box
from festpulse_ml.perception.camera import Camera


@dataclass
class _Track:
    tid: int
    xy: np.ndarray
    v: np.ndarray
    ts: float
    aspect: float = 0.5        # width / height of its last box
    hits: int = 1


def _aspect(b: Box) -> float:
    return max(b.x2 - b.x1, 1e-3) / max(b.y2 - b.y1, 1e-3)


def _ground(box: Box, camera: Camera) -> np.ndarray | None:
    g = camera.to_ground((box.x1 + box.x2) / 2, box.y2)          # feet point
    return None if g is None else np.asarray(g[:2], float)


def _assign(cost: np.ndarray, limit: float) -> list[tuple[int, int]]:
    """One-to-one pairs (row, col) of least total cost, each under limit."""
    if cost.size == 0:
        return []
    try:
        import lap
        _, x, _ = lap.lapjv(cost, extend_cost=True, cost_limit=limit)
        return [(i, int(j)) for i, j in enumerate(x) if j >= 0]
    except ImportError:                                             # greedy fallback
        pairs, used_r, used_c = [], set(), set()
        for k in np.argsort(cost, axis=None):
            i, j = divmod(int(k), cost.shape[1])
            if cost[i, j] >= limit:
                break
            if i not in used_r and j not in used_c:
                pairs.append((i, j))
                used_r.add(i)
                used_c.add(j)
        return pairs


class GroundTracker:
    """Track ids from ground points; same interface as bridge.Tracker plus the camera."""

    needs_camera = True

    def __init__(self, gate_m: float = 0.35, max_speed: float = 4.0, max_age_s: float = 1.0,
                 confirm: int = 2, alpha: float = 0.6, beta: float = 0.2,
                 reshape: float = 2.5, reshape_cost: float = 0.6):
        self.gate_m, self.max_speed, self.max_age_s = gate_m, max_speed, max_age_s
        self.confirm, self.alpha, self.beta = confirm, alpha, beta
        self.reshape, self.reshape_cost = reshape, reshape_cost
        self.tracks: list[_Track] = []
        self._ids = itertools.count(1)
        self._ts: float | None = None

    def update(self, boxes: Sequence[Box], camera: Camera, ts: float) -> list[tuple[int, Box]]:
        pts = [_ground(b, camera) for b in boxes]
        idx = [i for i, p in enumerate(pts) if p is not None]
        det = np.array([pts[i] for i in idx]).reshape(-1, 2)
        self.tracks = [t for t in self.tracks if ts - t.ts <= self.max_age_s]
        pred = np.array([t.xy + t.v * (ts - t.ts) for t in self.tracks]).reshape(-1, 2)
        cost = np.linalg.norm(pred[:, None, :] - det[None, :, :], axis=2) if len(pred) and len(det) \
            else np.zeros((len(pred), len(det)))
        # The gate grows with the time since a track was last seen, at max_speed. Costs are
        # in gates: leaving a track and a detection unmatched costs 0.5 each, so a missed
        # person's track does not take a neighbour's detection (and so on down the row).
        gaps = np.array([ts - t.ts for t in self.tracks]).reshape(-1, 1)
        rel = cost / (self.gate_m + self.max_speed * gaps)
        # A box that changed shape a lot (standing -> lying) matches only a very close track:
        # otherwise runners crossing the spot of someone lying in a pit take their detection.
        if len(self.tracks) and len(det):
            det_aspect = np.array([_aspect(boxes[i]) for i in idx])
            trk_aspect = np.array([t.aspect for t in self.tracks])
            reshaped = np.abs(np.log(det_aspect[None, :] / trk_aspect[:, None])) > np.log(self.reshape)
            rel = rel + np.where(reshaped, self.reshape_cost, 0.0)
        pairs = _assign(np.where(rel <= 1.0, rel, 1e3), 1.0)
        out, matched_t, matched_d = [], set(), set()
        for ti, di in pairs:
            t = self.tracks[ti]
            dt = max(ts - t.ts, 1e-3)
            r = det[di] - pred[ti]
            a = _aspect(boxes[idx[di]])
            if abs(np.log(a / t.aspect)) > np.log(self.reshape):   # a fall: it stops where it lies
                t.xy, t.v = det[di].copy(), np.zeros(2)
            else:
                t.xy = pred[ti] + self.alpha * r
                t.v = t.v + self.beta * r / dt
            t.aspect = a
            t.ts, t.hits = ts, t.hits + 1
            matched_t.add(ti)
            matched_d.add(di)
            if t.hits >= self.confirm:
                out.append((t.tid, boxes[idx[di]]))
        for di in range(len(det)):
            if di not in matched_d:
                self.tracks.append(_Track(next(self._ids), det[di].copy(), np.zeros(2), ts,
                                          _aspect(boxes[idx[di]])))
        return out
