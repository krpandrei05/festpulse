"""Shared helpers for track-based rules: one SensorWindow -> per-track ground series.

Everything is in site metres and seconds from FrameObs.ts, never frame counts, so rules
behave the same at 1-10 fps with dropped frames. Observations without a ground point are
left out: the rules reason about positions on the ground.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from fp_contracts.ml import SensorWindow

DOWN_CLASS = "person_down"
KP_MIN_CONF = 0.3
KP_MAX_CAMERA_HEIGHT_M = 20.0   # keypoints are noise from drones (architecture §12)


@dataclass(frozen=True)
class Series:
    track_id: int
    ts: np.ndarray       # (n,) seconds, increasing
    xy: np.ndarray       # (n, 2) metres
    down: np.ndarray     # (n,) bool
    conf: np.ndarray     # (n,) box confidence
    sigma: np.ndarray    # (n,) ground sigma, metres
    path_m: float = 0.0  # length of the path through the observations, metres

    def since(self, t: float) -> "Series":
        k = int(np.searchsorted(self.ts, t))
        xy = self.xy[k:]
        path = float(np.linalg.norm(np.diff(xy, axis=0), axis=1).sum()) if len(xy) > 1 else 0.0
        return Series(self.track_id, self.ts[k:], xy, self.down[k:], self.conf[k:], self.sigma[k:], path)

    @property
    def span_s(self) -> float:
        return float(self.ts[-1] - self.ts[0]) if len(self.ts) > 1 else 0.0

    @property
    def speed(self) -> float:
        """Mean speed along the path, m/s."""
        return self.path_m / self.span_s if self.span_s > 0 else 0.0

    @property
    def straightness(self) -> float:
        """Net displacement / path length: 1 = straight line, near 0 = back and forth."""
        path = self.path_m
        return float(np.linalg.norm(self.xy[-1] - self.xy[0]) / path) if path > 0 else 1.0

    @cached_property
    def mean_xy(self) -> np.ndarray:
        return self.xy.mean(axis=0)

    @cached_property
    def spread(self) -> float:
        """RMS distance from the mean position, metres. Unlike speed, it does not grow with
        the frame rate when positions jitter."""
        return float(np.sqrt(((self.xy - self.mean_xy) ** 2).sum(axis=1).mean())) if len(self.xy) else 0.0


def agitated(tracks: dict[int, "Series"], min_span_s: float, min_speed: float, max_straightness: float,
             min_spread_m: float, above_crowd: float, crowd_m: float,
             max_floor_m: float = 0.5) -> list["Series"]:
    """Tracks that move fast without travelling, and more than position noise explains.

    Speed along the path grows with per-frame jitter: a detector box bottom shaking 2 px
    from a fixed camera 30-45 m away makes people who only dance look like they run at
    1-3 m/s. So a track must also spread at least min_spread_m around its mean position
    and above_crowd x the median spread of the tracks within crowd_m of it (the same
    distance from the camera, so the same jitter): the crowd's own spread is the noise floor.
    The floor is capped at max_floor_m, about the most a detector's jitter gives (2 px from
    45 m), so a pit with nobody calm around it does not raise its own floor.
    """
    cand = [s for s in tracks.values() if s.span_s >= min_span_s and s.speed >= min_speed
            and s.straightness <= max_straightness and s.spread >= min_spread_m]
    if not cand:
        return []
    all_tracks = list(tracks.values())
    means = np.array([s.mean_xy for s in all_tracks])
    spreads = np.array([s.spread for s in all_tracks])
    cand_means = np.array([s.mean_xy for s in cand])
    near = np.linalg.norm(cand_means[:, None, :] - means[None, :, :], axis=2) <= crowd_m
    with np.errstate(all="ignore"):
        floor = np.nanmedian(np.where(near, spreads[None, :], np.nan), axis=1)
    floor = np.where(near.sum(axis=1) >= 5, np.minimum(floor, max_floor_m), 0.0)
    return [s for s, f in zip(cand, floor) if s.spread >= above_crowd * f]


def _torso_horizontal(kp: np.ndarray) -> bool:
    torso = kp[[5, 6, 11, 12]]                      # COCO-17 shoulders and hips
    if (torso[:, 2] < KP_MIN_CONF).any():
        return False
    dx, dy = torso[:2, :2].mean(axis=0) - torso[2:, :2].mean(axis=0)
    return bool(abs(dx) > abs(dy))                  # torso closer to horizontal than vertical


def series(window: SensorWindow) -> dict[int, Series]:
    use_kp = window.camera_height_m <= KP_MAX_CAMERA_HEIGHT_M
    rows = [(o.track_id, f.ts, o.ground[0], o.ground[1],
             o.box.cls == DOWN_CLASS or (use_kp and o.keypoints is not None
                                         and _torso_horizontal(o.keypoints)),
             o.box.conf, o.sigma_m)
            for f in window.frames for o in f.tracks if o.ground is not None]
    if not rows:
        return {}
    a = np.fromiter(itertools.chain.from_iterable(rows), float, 7 * len(rows)).reshape(-1, 7)
    a = a[np.lexsort((a[:, 1], a[:, 0]))]            # by track, then time
    tid_a, ts_a, xy = a[:, 0].astype(int), a[:, 1], a[:, 2:4]
    down_a, conf_a, sigma_a = a[:, 4].astype(bool), a[:, 5], a[:, 6]
    cuts = np.flatnonzero(np.diff(tid_a)) + 1
    starts = np.r_[0, cuts]
    step = np.r_[np.linalg.norm(np.diff(xy, axis=0), axis=1), 0.0]
    step[cuts - 1] = 0.0                              # no step across two tracks
    step[-1] = 0.0
    paths = np.add.reduceat(step, starts)
    out = {}
    for a, b, path in zip(starts, np.r_[cuts, len(tid_a)], paths.tolist()):
        t = int(tid_a[a])
        out[t] = Series(t, ts_a[a:b], xy[a:b], down_a[a:b], conf_a[a:b], sigma_a[a:b], path)
    return out


class Flat:
    """All observations of a window in one array, for vectorised per-track reductions."""

    def __init__(self, tracks: dict[int, Series]):
        self.ids = list(tracks)
        lens = [len(tracks[t].ts) for t in self.ids]
        self.starts = np.r_[0, np.cumsum(lens)[:-1]].astype(int)
        self.xy = np.concatenate([tracks[t].xy for t in self.ids]) if self.ids else np.zeros((0, 2))

    def min_distance(self, point: np.ndarray) -> dict[int, float]:
        """Closest each track came to a point during the window."""
        if not self.ids:
            return {}
        d = np.linalg.norm(self.xy - point, axis=1)
        return dict(zip(self.ids, np.minimum.reduceat(d, self.starts).tolist()))


def window_end(window: SensorWindow) -> float | None:
    return window.frames[-1].ts if window.frames else None


def clusters(points: np.ndarray, link_m: float) -> list[np.ndarray]:
    """Single-linkage groups of points closer than link_m; returns index arrays."""
    n = len(points)
    if n == 0:
        return []
    near = np.linalg.norm(points[:, None, :] - points[None, :, :], axis=2) < link_m
    label = np.arange(n)
    while True:                                     # spread the smallest index through each group
        new = np.where(near, label[None, :], n).min(axis=1)
        if (new == label).all():
            break
        label = new
    return [np.flatnonzero(label == k) for k in np.unique(label)]


def trailing_down(s: Series, end: float, max_gap_s: float) -> tuple[float, float] | None:
    """(down_for_s, drift_m) of the run of down observations that reaches the window's end."""
    if not len(s.ts) or not s.down[-1] or end - s.ts[-1] > max_gap_s:
        return None
    k = len(s.ts) - 1
    while k > 0 and s.down[k - 1] and s.ts[k] - s.ts[k - 1] <= max_gap_s:
        k -= 1
    run = s.xy[k:]
    drift = float(np.linalg.norm(run - run[0], axis=1).max())
    return end - float(s.ts[k]), drift
