"""cyclic-motion@1: rule twin of the moshpit model (DD §8, architecture §19 point 5).

A pit is a group of at least `min_pit` agitated tracks (fast, not travelling). It is:
- "normal" when its motion is circular (one turning direction around the centre) or
  repeating (in-and-out, radial direction reversing), and no incident signal is present;
- "incident" when a person is down inside it for `down_s` while it goes on, or people run
  away from a point inside it.
Stage context can only raise confidence in "normal" right after a drop; it never hides an
incident signal (DD §9.3). Outputs activities only; fallen-person and fight candidates come
from their own analyzers.
"""

from __future__ import annotations

import numpy as np

from fp_contracts.ml import ActivityOut, AnalysisOut, SensorWindow, StageContext
from festpulse_ml.rules.asym_motion import flight_groups
from festpulse_ml.rules.tracks import Flat, Series, agitated, clusters, series, trailing_down, window_end


def _turning_and_reversals(members: list[Series], centre: np.ndarray,
                           min_step_m: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
    """Per member: mean angular velocity around the centre (rad/s), and how often the radial
    direction (toward/away from the centre) flips. Vectorised over all members at once."""
    lens = np.array([len(s.ts) for s in members])
    starts = np.r_[0, np.cumsum(lens)[:-1]]
    owner = np.repeat(np.arange(len(members)), lens)
    rel = np.concatenate([s.xy for s in members]) - centre
    same = owner[1:] == owner[:-1]                     # consecutive points of one track

    dang = np.diff(np.arctan2(rel[:, 1], rel[:, 0]))
    dang = (dang + np.pi) % (2 * np.pi) - np.pi        # wrapped angle step
    turned = np.bincount(owner[1:][same], weights=dang[same], minlength=len(members))
    spans = np.array([s.span_s for s in members])
    turning = np.divide(turned, spans, out=np.zeros(len(members)), where=spans > 0)

    dr = np.diff(np.linalg.norm(rel, axis=1))
    keep = same & (np.abs(dr) >= min_step_m)
    sign, who = np.sign(dr[keep]), owner[1:][keep]
    flips = (sign[1:] != sign[:-1]) & (who[1:] == who[:-1])
    reversals = np.bincount(who[1:][flips], minlength=len(members))
    return turning, reversals


class CyclicMotion:
    name = "cyclic-motion"
    version = "1"
    method = "rule"
    incident_types = ()
    window_s = 10.0

    def __init__(self, agitated_speed: float = 1.0, max_straightness: float = 0.6,
                 link_m: float = 4.0, min_pit: int = 5, cyclic_min: float = 0.5,
                 down_s: float = 3.0, max_gap_s: float = 1.5, after_drop_s: float = 60.0,
                 flight_recent_s: float = 2.0, flight_speed: float = 2.5, flight_min: int = 3,
                 flight_cos: float = 0.7, flight_frac: float = 0.6,
                 min_spread_m: float = 0.6, above_crowd: float = 2.0, crowd_m: float = 8.0):
        self.agitated_speed = agitated_speed
        self.min_spread_m, self.above_crowd, self.crowd_m = min_spread_m, above_crowd, crowd_m
        self.max_straightness = max_straightness
        self.link_m = link_m
        self.min_pit = min_pit
        self.cyclic_min = cyclic_min
        self.down_s = down_s
        self.max_gap_s = max_gap_s
        self.after_drop_s = after_drop_s
        self.flight = (flight_recent_s, flight_speed, flight_min, flight_cos, flight_frac)

    def analyze(self, window: SensorWindow, stage: StageContext | None) -> AnalysisOut:
        end = window_end(window)
        if end is None:
            return AnalysisOut([], [])
        tracks = series(window)
        moving = agitated(tracks, 0.3 * self.window_s, self.agitated_speed, self.max_straightness,
                          self.min_spread_m, self.above_crowd, self.crowd_m)
        if len(moving) < self.min_pit:
            return AnalysisOut([], [])
        centres = np.array([s.mean_xy for s in moving])
        flat = Flat(tracks)
        flight = flight_groups(tracks, end, *self.flight)
        down_for = {t: d[0] for t, s in tracks.items()
                    if (d := trailing_down(s, end, self.max_gap_s)) and d[0] >= self.down_s}
        activities = []
        for group in clusters(centres, self.link_m):
            if len(group) < self.min_pit:
                continue
            members = [moving[i] for i in group]
            centre = np.concatenate([s.xy for s in members]).mean(axis=0)
            dist = np.concatenate([np.linalg.norm(s.xy - centre, axis=1) for s in members])
            radius = float(np.percentile(dist, 80)) + 1.0

            w, flips = _turning_and_reversals(members, centre)
            circular = float(abs(w.sum()) / np.abs(w).sum()) if np.abs(w).sum() > 0 else 0.0
            repeating = float(np.mean(flips >= 2))
            cyclic = max(circular, repeating)

            closest = flat.min_distance(centre)        # in the pit at some point of the window
            inside = {t: s for t, s in tracks.items() if closest[t] <= radius}
            down = [down_for[t] for t in inside if t in down_for]
            fled = flight is not None and np.linalg.norm(flight[0] - centre) <= radius

            if down or fled:
                state, conf = "incident", min(1.0, 0.6 + 0.1 * (len(down) + fled))
            else:
                state = "normal"
                conf = 0.4 + 0.5 * min(1.0, cyclic / self.cyclic_min) * min(1.0, cyclic + 0.2)
                if stage and stage.since_drop_s is not None and stage.since_drop_s <= self.after_drop_s:
                    conf += 0.1                             # a pit right after a drop is expected
            activities.append(ActivityOut(kind="moshpit", state=state, conf=round(min(conf, 1.0), 3),
                                          center=(float(centre[0]), float(centre[1])),
                                          radius_m=round(radius, 2)))
        return AnalysisOut(candidates=[], activities=activities)
