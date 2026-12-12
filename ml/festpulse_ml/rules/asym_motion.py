"""asym-motion@1: rule twin of the fight model (DD §8 "Fight fallback").

Two signals, both raised as `fight` candidates:
- fight: high motion energy concentrated on 2-4 nearby tracks that move back and forth
  (not travelling, not cyclic), with few agitated people around them, unlike a moshpit;
- flight: at least 3 tracks running fast away from one point (evidence "flight" = 1).
"""

from __future__ import annotations

import numpy as np

from fp_contracts.ml import AnalysisOut, CandidateOut, IncidentType, SensorWindow, StageContext
from festpulse_ml.rules.tracks import Series, agitated, clusters, series, window_end


def flight_groups(tracks: dict[int, Series], end: float, recent_s: float, min_speed: float,
                  min_tracks: int, min_cos: float, min_frac: float):
    """Tracks running away from a common point over the last recent_s: (origin, ids, speed)."""
    fast = []
    for tid, s in tracks.items():
        r = s.since(end - recent_s)
        if r.span_s >= 0.5 * recent_s:
            d = r.xy[-1] - r.xy[0]
            v = np.linalg.norm(d) / r.span_s
            if v >= min_speed:
                fast.append((tid, r.xy[0], d, v))
    if len(fast) < min_tracks:
        return None
    starts = np.array([f[1] for f in fast])
    origin = starts.mean(axis=0)
    away = []
    for tid, p0, d, v in fast:
        radial = p0 - origin
        if np.linalg.norm(radial) < 0.3:
            continue
        cos = float(radial @ d / (np.linalg.norm(radial) * np.linalg.norm(d)))
        if cos >= min_cos:
            away.append((tid, v))
    if len(away) < min_tracks or len(away) < min_frac * len(fast):
        return None
    return origin, tuple(sorted(t for t, _ in away)), float(np.mean([v for _, v in away]))


class AsymMotion:
    name = "asym-motion"
    version = "1"
    method = "rule"
    incident_types = (IncidentType.FIGHT,)
    window_s = 4.0

    def __init__(self, agitated_speed: float = 1.2, max_straightness: float = 0.5,
                 link_m: float = 2.5, group_min: int = 2, group_max: int = 4,
                 around_m: float = 6.0, max_agitated_around: int = 1,
                 flight_recent_s: float = 2.0, flight_speed: float = 2.0, flight_min: int = 3,
                 flight_cos: float = 0.7, flight_frac: float = 0.6,
                 min_spread_m: float = 0.35, above_crowd: float = 2.0, crowd_m: float = 6.0):
        self.agitated_speed = agitated_speed
        self.min_spread_m, self.above_crowd, self.crowd_m = min_spread_m, above_crowd, crowd_m
        self.max_straightness = max_straightness
        self.link_m = link_m
        self.group_min, self.group_max = group_min, group_max
        self.around_m = around_m
        self.max_agitated_around = max_agitated_around
        self.flight = (flight_recent_s, flight_speed, flight_min, flight_cos, flight_frac)

    def analyze(self, window: SensorWindow, stage: StageContext | None) -> AnalysisOut:
        # stage is unused: context never blocks a fight or flight (DD §9.3)
        end = window_end(window)
        if end is None:
            return AnalysisOut([], [])
        tracks = series(window)
        out = self._fights(tracks)
        flight = flight_groups(tracks, end, *self.flight)
        if flight is not None:
            origin, ids, speed = flight
            sigma = float(np.mean([tracks[t].sigma[-1] for t in ids]))
            out.append(CandidateOut(
                type=IncidentType.FIGHT, conf=round(min(1.0, 0.5 + 0.1 * len(ids)), 3),
                ground=(float(origin[0]), float(origin[1])), sigma_m=sigma + 1.0, track_ids=ids,
                evidence={"flight": 1.0, "fleeing_tracks": float(len(ids)),
                          "mean_speed_mps": round(speed, 2)}))
        return AnalysisOut(candidates=out, activities=[])

    def _fights(self, tracks: dict[int, Series]) -> list[CandidateOut]:
        agitated_tracks = agitated(tracks, 0.4 * self.window_s, self.agitated_speed, self.max_straightness,
                                   self.min_spread_m, self.above_crowd, self.crowd_m)
        if not agitated_tracks:
            return []
        centres = np.array([s.mean_xy for s in agitated_tracks])
        out = []
        for group in clusters(centres, self.link_m):
            if not self.group_min <= len(group) <= self.group_max:
                continue
            centre = centres[group].mean(axis=0)
            others = np.delete(np.arange(len(agitated_tracks)), group)
            around = int((np.linalg.norm(centres[others] - centre, axis=1) <= self.around_m).sum())
            if around > self.max_agitated_around:
                continue                                   # many agitated around: a pit, not a fight
            members = [agitated_tracks[i] for i in group]
            speed = float(np.mean([s.speed for s in members]))
            conf = float(np.mean([s.conf.mean() for s in members])) * min(1.0, speed / (2 * self.agitated_speed))
            out.append(CandidateOut(
                type=IncidentType.FIGHT, conf=round(conf, 3),
                ground=(float(centre[0]), float(centre[1])),
                sigma_m=float(np.mean([s.sigma[-1] for s in members])),
                track_ids=tuple(sorted(s.track_id for s in members)),
                evidence={"flight": 0.0, "agitated_tracks": float(len(members)),
                          "mean_speed_mps": round(speed, 2),
                          "straightness": round(float(np.mean([s.straightness for s in members])), 2),
                          "agitated_around": float(around)}))
        return out
