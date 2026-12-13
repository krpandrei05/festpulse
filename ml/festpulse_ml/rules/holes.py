"""hole-events@1: holes in a dense crowd, from one image's detections on the ground.

Each FrameObs of the window is taken as one image's detections (the counting drone takes
an image every 1-2 s). On the newest image:
1. density map on the ground: people per cell (`cell_m`, 1-2 m), Gaussian smoothed;
2. black top-hat: grey closing with a disc of `close_r_m` minus the density, i.e. how far a
   cell is below the crowd that surrounds it;
3. a hole is a connected group of cells well below their surroundings (`empty_frac` of the
   closed map) inside a crowd (`crowd_min`), closed all around: at least `ring_closed` of a
   ring `ring_m` outside it is crowd (otherwise it is the crowd's edge or the image's edge).

Each hole is then classified:
- moshpit, state "normal": a large round hole (diameter `pit_d`, roundness `pit_round`)
  whose ring is denser than the image's typical crowd (`pit_ring`: the moshers' audience
  packs around it; a gap left by a structure has an ordinary crowd around it), with crowd
  `outer_m` further out too (not at the crowd's or the image's edge), that has existed for
  `persist_s` within `persist_m` of the same spot (on every image of that time);
- moshpit, state "incident": a pit with a person_down inside it that stays on the same spot
  (`down_match_m`) over `down_images` images; a mosher who falls and gets up is not one.
  `still_inside` (off) also counts anyone who stays put inside the pit: on fp-synth-v3 it
  gave 16-32 false incidents on normal pits, so it stays off;
- fight (candidate, `fights`, off): a small hole (diameter `fight_d`) with `fight_inside`
  people in it that has just appeared. Not tuned: it fired hundreds of times on dancing.

Moshpits are activities, fights are candidates; fallen-person candidates are left to
lying-persistence (as in cyclic-motion@1). Stage context is not used. numpy only.
Tuned on the tuning half of fp-synth-v3 (ml/scripts/holes_eval.py).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from fp_contracts.ml import (ActivityOut, AnalysisOut, CandidateOut, FrameObs, IncidentType,
                             SensorWindow, StageContext)


@dataclass(frozen=True)
class Hole:
    x: float
    y: float
    area_m2: float
    radius_m: float           # radius of the disc of the same area
    roundness: float          # area / area of the smallest centred disc holding it, 0..1
    ring_density: float       # people/m² on the ring `ring_m` outside the hole
    ring_closed: float        # share of that ring that is crowd, 0..1
    ring_ratio: float         # ring density / the image's typical crowd density
    depth: float              # closed - density at the hole's emptiest cell, people/m²

    @property
    def diameter_m(self) -> float:
        return 2 * self.radius_m


def density_map(points: np.ndarray, cell_m: float, sigma_m: float,
                margin_m: float = 0.0) -> tuple[np.ndarray, tuple[float, float]]:
    """(rows, cols) people/m² over the points' extent (+ margin), and the grid's origin."""
    pts = np.asarray(points, dtype=float).reshape(-1, 2)
    if len(pts) == 0:
        return np.zeros((1, 1), np.float32), (0.0, 0.0)
    x0 = math.floor((pts[:, 0].min() - margin_m) / cell_m) * cell_m
    y0 = math.floor((pts[:, 1].min() - margin_m) / cell_m) * cell_m
    cols = int(math.ceil((pts[:, 0].max() + margin_m - x0) / cell_m)) + 1
    rows = int(math.ceil((pts[:, 1].max() + margin_m - y0) / cell_m)) + 1
    c = ((pts[:, 0] - x0) // cell_m).astype(int)
    r = ((pts[:, 1] - y0) // cell_m).astype(int)
    counts = np.zeros((rows, cols))
    np.add.at(counts, (r, c), 1.0)
    return _gauss(counts / cell_m ** 2, sigma_m / cell_m).astype(np.float32), (x0, y0)


def _gauss(a: np.ndarray, sigma: float) -> np.ndarray:
    """Separable Gaussian blur; outside the map counts as empty (zero)."""
    if sigma <= 0:
        return a
    def band(n: int) -> np.ndarray:            # (n, n) blur matrix, zero outside the map
        i = np.arange(n)
        w = np.exp(-0.5 * ((i[:, None] - i[None, :]) / sigma) ** 2)
        return w / np.exp(-0.5 * (np.arange(-n, n + 1) / sigma) ** 2).sum()

    return band(a.shape[0]) @ a @ band(a.shape[1])


def _disc(radius: int) -> list[tuple[int, int]]:
    return [(dr, dc) for dr in range(-radius, radius + 1) for dc in range(-radius, radius + 1)
            if dr * dr + dc * dc <= radius * radius]


def _shift_reduce(a: np.ndarray, offsets: list[tuple[int, int]], fn, pad_value: float) -> np.ndarray:
    k = max(max(abs(dr), abs(dc)) for dr, dc in offsets)
    p = np.pad(a, k, constant_values=pad_value)
    h, w = a.shape
    out = None
    for dr, dc in offsets:
        s = p[k + dr:k + dr + h, k + dc:k + dc + w]
        out = s.copy() if out is None else fn(out, s)
    return out


def closing(a: np.ndarray, radius_cells: int) -> np.ndarray:
    """Grey closing with a disc: dilation (outside the map ignored), then erosion (idem)."""
    disc = _disc(max(1, radius_cells))
    dil = _shift_reduce(a, disc, np.maximum, -np.inf)
    return _shift_reduce(dil, disc, np.minimum, np.inf)


def _components(mask: np.ndarray) -> list[np.ndarray]:
    """8-connected groups of True cells, as (n, 2) arrays of (row, col)."""
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    rows, cols = mask.shape
    for r0, c0 in np.argwhere(mask):
        if seen[r0, c0]:
            continue
        seen[r0, c0] = True
        todo, cells = [(r0, c0)], []
        while todo:
            r, c = todo.pop()
            cells.append((r, c))
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < rows and 0 <= cc < cols and mask[rr, cc] and not seen[rr, cc]:
                        seen[rr, cc] = True
                        todo.append((rr, cc))
        out.append(np.array(cells))
    return out


def _sample(a: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
    """Values at (fractional) cell positions; NaN outside the map."""
    r, c = np.floor(rows).astype(int), np.floor(cols).astype(int)
    ok = (r >= 0) & (r < a.shape[0]) & (c >= 0) & (c < a.shape[1])
    out = np.full(r.shape, np.nan)
    out[ok] = a[r[ok], c[ok]]
    return out


def find_holes(density: np.ndarray, origin: tuple[float, float], cell_m: float, *,
               close_r_m: float = 7.0, crowd_min: float = 0.6, empty_frac: float = 0.4,
               min_area_m2: float = 1.5, max_area_m2: float = 150.0, ring_m: float = 1.5,
               ring_crowd_frac: float = 0.5, ring_closed: float = 0.75, outer_m: float = 2.0) -> list[Hole]:
    """Holes of a smoothed density map (people/m²). Thresholds relative to the closed map,
    so they hold from 1 to 3 people/m²."""
    closed = closing(density, int(round(close_r_m / cell_m)))
    crowded = density[density >= crowd_min]
    typical = float(np.median(crowded)) if crowded.size else crowd_min
    mask = (closed >= crowd_min) & (density <= empty_frac * closed)
    out = []
    for cells in _components(mask):
        area = len(cells) * cell_m ** 2
        if not min_area_m2 <= area <= max_area_m2:
            continue
        rc = cells.mean(axis=0)
        rad_cells = math.sqrt(len(cells) / math.pi)
        r_max = float(np.max(np.hypot(*(cells - rc).T))) + 0.5
        around = float(np.median(closed[cells[:, 0], cells[:, 1]]))
        ang = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        ring_r = max(rad_cells, r_max * 0.8) + max(ring_m / cell_m, 1.0)
        ring = _sample(density, rc[0] + 0.5 + ring_r * np.sin(ang), rc[1] + 0.5 + ring_r * np.cos(ang))
        crowd = np.nan_to_num(ring, nan=0.0) >= ring_crowd_frac * around
        if crowd.mean() < ring_closed:
            continue
        outer_r = ring_r + outer_m / cell_m          # no hole near the crowd's or the image's edge
        outer = _sample(density, rc[0] + 0.5 + outer_r * np.sin(ang), rc[1] + 0.5 + outer_r * np.cos(ang))
        if (np.nan_to_num(outer, nan=0.0) >= ring_crowd_frac * typical).mean() < ring_closed:
            continue
        out.append(Hole(x=origin[0] + (rc[1] + 0.5) * cell_m, y=origin[1] + (rc[0] + 0.5) * cell_m,
                        area_m2=float(area), radius_m=rad_cells * cell_m,
                        roundness=float(min(1.0, len(cells) / (math.pi * r_max ** 2))),
                        ring_density=float(np.nanmean(ring)), ring_closed=float(crowd.mean()),
                        ring_ratio=float(np.nanmean(ring)) / typical,
                        depth=float(np.max(closed[cells[:, 0], cells[:, 1]] - density[cells[:, 0], cells[:, 1]]))))
    return out


def _ground(frame: FrameObs, down: bool | None = None) -> np.ndarray:
    pts = [t.ground for t in frame.tracks if t.ground is not None
           and (down is None or (t.box.cls == "person_down") == down)]
    return np.array(pts, dtype=float).reshape(-1, 2)


class HoleEvents:
    name = "hole-events"
    version = "1"
    method = "rule"
    incident_types = (IncidentType.FIGHT,)
    window_s = 12.0

    def __init__(self, cell_m: float = 1.0, sigma_m: float = 0.7, close_r_m: float = 7.0,
                 crowd_min: float = 0.6, empty_frac: float = 0.4, ring_m: float = 1.5,
                 ring_crowd_frac: float = 0.5, ring_closed: float = 0.75, outer_m: float = 2.0,
                 fights: bool = False, pit_d: tuple[float, float] = (3.0, 12.0), pit_round: float = 0.45, pit_ring: float = 1.3,
                 fight_d: tuple[float, float] = (1.5, 4.0), fight_inside: tuple[int, int] = (2, 4),
                 inside_margin_m: float = 0.0, appear_s: float = 10.0, appear_frac: float = 0.6,
                 down_images: int = 3, down_match_m: float = 1.0, down_margin_m: float = 1.0,
                 still_inside: bool = False, still_match_m: float = 0.6, persist_s: float = 3.0,
                 persist_m: float = 2.0):
        self.cell_m, self.sigma_m = cell_m, sigma_m
        self.hole_params = dict(close_r_m=close_r_m, crowd_min=crowd_min, empty_frac=empty_frac,
                                ring_m=ring_m, ring_crowd_frac=ring_crowd_frac, ring_closed=ring_closed,
                                outer_m=outer_m)
        self.fights = fights
        self.pit_d, self.pit_round, self.pit_ring = pit_d, pit_round, pit_ring
        self.fight_d, self.fight_inside = fight_d, fight_inside
        self.inside_margin_m = inside_margin_m
        self.appear_s, self.appear_frac = appear_s, appear_frac
        self.down_images, self.down_match_m, self.down_margin_m = down_images, down_match_m, down_margin_m
        self.still_inside, self.still_match_m = still_inside, still_match_m
        self.persist_s, self.persist_m = persist_s, persist_m
        self._memo: dict[tuple, list[Hole]] = {}

    def _holes(self, sensor: str, frame: FrameObs) -> list[Hole]:
        key = (sensor, frame.ts, frame.frame_id)
        if key not in self._memo:
            if len(self._memo) > 64:
                self._memo.clear()
            self._memo[key] = self.holes(frame)
        return self._memo[key]

    def _persists(self, sensor: str, frames: Sequence[FrameObs], h: Hole, d_range) -> bool:
        """The hole (same size range, within persist_m of the same spot) is on every image
        back to one at least persist_s old: it has existed for persist_s (a gap between
        dancers lasts an image or two)."""
        now = frames[-1].ts
        for f in reversed(frames[:-1]):
            if not any(math.dist((g.x, g.y), (h.x, h.y)) <= self.persist_m
                       and d_range[0] * 0.7 <= g.diameter_m <= d_range[1] * 1.3
                       for g in self._holes(sensor, f)):
                return False
            if now - f.ts >= self.persist_s - 1e-6:
                return True
        return self.persist_s <= 0

    def holes(self, frame: FrameObs) -> list[Hole]:
        pts = _ground(frame)
        if len(pts) < 10:
            return []
        density, origin = density_map(pts, self.cell_m, self.sigma_m, margin_m=2 * self.cell_m)
        return find_holes(density, origin, self.cell_m, **self.hole_params)

    def analyze(self, window: SensorWindow, stage: StageContext | None) -> AnalysisOut:
        frames = sorted(window.frames, key=lambda f: f.ts)
        if not frames:
            return AnalysisOut([], [])
        now = frames[-1]
        seen = [t for t in now.tracks if t.ground is not None]
        pts = np.array([t.ground for t in seen], dtype=float).reshape(-1, 2)
        candidates, activities = [], []
        sensor = window.sensor_id
        for h in self._holes(sensor, now):
            close = np.hypot(*(pts - (h.x, h.y)).T) <= h.radius_m + self.inside_margin_m
            near = [t for t, c in zip(seen, close) if c]
            inside = len(near)
            if (self.fights and self.fight_d[0] <= h.diameter_m <= self.fight_d[1]
                    and self.fight_inside[0] <= inside <= self.fight_inside[1]
                    and self._persists(sensor, frames, h, self.fight_d) and self._appeared(frames, h)):
                candidates.append(CandidateOut(
                    IncidentType.FIGHT, conf=0.6, ground=(h.x, h.y), sigma_m=max(1.0, h.radius_m),
                    track_ids=tuple(t.track_id for t in near),
                    evidence={"area_m2": h.area_m2, "inside": float(inside),
                              "ring_density": h.ring_density, "roundness": h.roundness}))
                continue
            if (self.pit_d[0] <= h.diameter_m <= self.pit_d[1] and h.roundness >= self.pit_round
                    and h.ring_ratio >= self.pit_ring and self._persists(sensor, frames, h, self.pit_d)):
                incident = self._down_stays(frames, h)
                activities.append(ActivityOut("moshpit", "incident" if incident else "normal",
                                              conf=0.7 if incident else 0.6, center=(h.x, h.y),
                                              radius_m=h.radius_m))
        return AnalysisOut(candidates, activities)

    def _appeared(self, frames: Sequence[FrameObs], h: Hole) -> bool:
        """On an earlier image of the last appear_s, the hole's disc was crowd."""
        now = frames[-1].ts
        area = math.pi * max(h.radius_m, 1.0) ** 2
        for f in frames[:-1]:
            if now - f.ts > self.appear_s:
                continue
            pts = _ground(f)
            if not len(pts):
                continue
            n = int(np.sum(np.hypot(*(pts - (h.x, h.y)).T) <= max(h.radius_m, 1.0)))
            if n / area >= self.appear_frac * h.ring_density:
                return True
        return False

    def _down_stays(self, frames: Sequence[FrameObs], h: Hole) -> bool:
        """A person_down inside the pit now, on the same spot in the last down_images images.
        still_inside: when the detector gives no person_down (a top-down view hardly tells
        lying from standing), anyone inside the pit who stays within still_match_m over those
        images counts too: moshers keep moving, a fallen person does not."""
        recent = frames[-self.down_images:]
        if len(recent) < self.down_images:
            return False
        reach = h.radius_m + self.down_margin_m

        def stays(p, down: bool | None, match: float) -> bool:
            return all(len(d := _ground(f, down=down)) and np.min(np.hypot(*(d - p).T)) <= match
                       for f in recent[:-1])

        for p in _ground(recent[-1], down=True):
            if math.dist(p, (h.x, h.y)) <= reach and stays(p, True, self.down_match_m):
                return True
        if self.still_inside:
            for p in _ground(recent[-1]):
                if math.dist(p, (h.x, h.y)) <= h.radius_m and stays(p, None, self.still_match_m):
                    return True
        return False
