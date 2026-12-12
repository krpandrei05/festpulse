"""density-threshold@1: rule twin for critical density (DD §8, architecture §12).

Thresholds apply per cell of the ground map, which central has already smoothed
(architecture §6.4). Neighbouring cells over the threshold make one candidate, with
evidence["level"]: 2 = attention, 3 = critical. A region is critical when one of its cells has
been at the critical density for `sustain_s` (unobserved stretches, NaN or missing maps, up to
`max_gap_s` do not restart that clock), or at once when a dense cell is in turbulent or
counter-flow motion held for `turbulence_s`: the directions of the moving dense cells around it
nearly cancel out. A critical candidate is placed on the critical cells only, one per group of
them; a region with none is one attention candidate.

The info threshold raises no candidate (map only, no incident: architecture §7.6); central reads
it through `map_level` to colour its density map.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from fp_contracts.ml import CandidateOut, GroundGrid, IncidentType, StageContext

ATTENTION, CRITICAL = 2, 3


def _regions(mask: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """8-connected groups of True cells, as (rows, cols) index arrays."""
    left = {(int(r), int(c)) for r, c in np.argwhere(mask)}
    out = []
    while left:
        first = min(left)
        left.remove(first)
        todo, cells = [first], [first]
        while todo:
            r, c = todo.pop()
            for n in [(r + dr, c + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)]:
                if n in left:
                    left.remove(n)
                    todo.append(n)
                    cells.append(n)
        rows, cols = np.array(sorted(cells)).T
        out.append((rows, cols))
    return out


def _same_map(a: GroundGrid, b: GroundGrid) -> bool:
    return a.origin == b.origin and a.cell_m == b.cell_m and a.density.shape == b.density.shape


def _around(a: np.ndarray) -> np.ndarray:
    """Per cell, the sum over its 3 x 3 neighbourhood (cells outside the map add nothing)."""
    p = np.pad(a, [(1, 1), (1, 1)] + [(0, 0)] * (a.ndim - 2))
    rows = p[:-2] + p[1:-1] + p[2:]
    return rows[:, :-2] + rows[:, 1:-1] + rows[:, 2:]


class DensityThreshold:
    name = "density-threshold"
    version = "1"
    method = "rule"
    incident_types = (IncidentType.CRITICAL_DENSITY,)
    window_s = 15.0

    def __init__(self, info: float = 2.0, attention: float = 4.0, critical: float = 5.0,
                 sustain_s: float = 10.0, max_gap_s: float = 3.0, min_speed: float = 0.3,
                 min_moving_cells: int = 3, turbulence_coherence: float = 0.5,
                 turbulence_s: float = 3.0):
        self.info = info                # people/m²
        self.attention = attention
        self.critical = critical
        self.sustain_s = sustain_s
        self.max_gap_s = max_gap_s      # unobserved time tolerated inside a critical run
        self.min_speed = min_speed                  # m/s; slower cells have no direction
        self.min_moving_cells = min_moving_cells    # in the 3 x 3 around a dense cell
        self.turbulence_coherence = turbulence_coherence  # 1 = one direction, 0 = cancel out
        self.turbulence_s = turbulence_s
        self.window_s = max(type(self).window_s, max(sustain_s, turbulence_s) + max_gap_s)

    def map_level(self, people_per_m2: float) -> str | None:
        """The level of a single reading: None, "info" or "attention". Critical is never one
        reading, it needs time or motion, so only a candidate reports it."""
        if people_per_m2 >= self.attention:
            return "attention"
        return "info" if people_per_m2 >= self.info else None

    def _critical_for(self, history: Sequence[GroundGrid]) -> np.ndarray:
        """Per cell, for how many seconds up to the last map it has been at critical density."""
        last = history[-1]
        since = np.full(last.density.shape, last.ts)    # start of each cell's run
        alive = last.density >= self.critical
        for g in reversed(history[:-1]):
            if not _same_map(g, last):
                continue
            alive &= since - g.ts <= self.max_gap_s      # `since` is also the last sighting
            alive &= ~(g.density < self.critical)        # NaN = unobserved, not "below"
            since[alive & (g.density >= self.critical)] = g.ts
            if not alive.any():
                break
        return np.where(last.density >= self.critical, last.ts - since, 0.0)

    def _turbulent_for(self, history: Sequence[GroundGrid]) -> np.ndarray:
        """Per cell, for how many seconds up to the last map it has been turbulent; -1 = not now."""
        last = history[-1]
        since = np.full(last.density.shape, last.ts)
        now = alive = self._turbulent(last)
        for g in reversed(history[:-1]):
            if not alive.any():
                break
            if not _same_map(g, last):
                continue
            judged = ~np.isnan(g.density) & (g.velocity is not None)
            if g.velocity is not None:              # no known velocity around = unobserved
                judged &= _around(np.isfinite(g.velocity).all(axis=2).astype(float)) > 0
            hit = self._turbulent(g)
            alive = alive & (since - g.ts <= self.max_gap_s) & (hit | ~judged)
            since[alive & hit] = g.ts
        return np.where(now, last.ts - since, -1.0)

    def _turbulent(self, grid: GroundGrid) -> np.ndarray:
        """Per cell, whether the moving dense cells in the 3 x 3 around it head against each other."""
        velocity = grid.velocity
        if velocity is None:
            return np.zeros(grid.density.shape, dtype=bool)
        speed = np.linalg.norm(velocity, axis=2)
        # False for NaN (unknown); sparse neighbours (aisles, pit edges) do not decide
        moving = (speed >= self.min_speed) & (grid.density >= self.attention)
        heading = np.where(moving[..., None], velocity / np.where(moving, speed, 1.0)[..., None], 0.0)
        count = _around(moving.astype(float))
        resultant = np.linalg.norm(_around(heading), axis=2)
        return (count >= self.min_moving_cells) & (resultant < self.turbulence_coherence * count)

    def analyze(self, history: Sequence[GroundGrid], stage: StageContext | None) -> list[CandidateOut]:
        # stage is unused: context never blocks a crush (DD §9.3)
        if not history:
            return []
        grid = history[-1]
        critical_for = self._critical_for(history)
        turbulent_for = self._turbulent_for(history)
        dense = grid.density >= self.attention
        critical = dense & ((critical_for >= self.sustain_s - 1e-6)
                            | (turbulent_for >= self.turbulence_s - 1e-6))
        found = [(CRITICAL, cells) for cells in _regions(critical)]
        found += [(ATTENTION, (rows, cols)) for rows, cols in _regions(dense)
                  if not critical[rows, cols].any()]
        out = []
        for level, (rows, cols) in found:
            d = grid.density[rows, cols].astype(float)
            x = grid.origin[0] + (np.average(cols, weights=d) + 0.5) * grid.cell_m
            y = grid.origin[1] + (np.average(rows, weights=d) + 0.5) * grid.cell_m
            peak = float(d.max())
            sustained = max(0.0, float(critical_for[rows, cols].max()))
            turbulent_s = max(0.0, float(turbulent_for[rows, cols].max()))
            out.append(CandidateOut(
                type=IncidentType.CRITICAL_DENSITY,
                conf=round(min(1.0, peak / self.critical), 3),
                ground=(float(x), float(y)), sigma_m=grid.cell_m, track_ids=(),
                evidence={"level": float(level), "peak_density": round(peak, 2),
                          "area_m2": float(len(d) * grid.cell_m ** 2),
                          "sustained_s": round(sustained, 2), "turbulent_s": round(turbulent_s, 2),
                          "turbulence": float(turbulent_for[rows, cols].max() >= self.turbulence_s - 1e-6)}))
        return out
