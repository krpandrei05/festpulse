"""Evaluation harness for SensorAnalyzers: a model vs. its rule twin (architecture §12, S5).

Pipeline, per episode and camera of a simulator dataset:
1. windows from labels with edge-like noise (data.synth_windows), every 1/rate_hz seconds,
   as the central calls analyzers at 2 Hz;
2. the analyzer's candidates (and moshpit activities in state "incident") -> Detections;
3. Detections -> Alarms with the central's single-sensor raising rule (services/central
   flow.py: a run of same-type candidates within same_place_m, gaps <= max_gap_s, raised
   once it has lasted persist_s for its type; later ones near an open alarm attach to it),
   so the numbers are alarms the demo would show;
4. Alarms vs. the episode's events -> per incident type: recall, precision, time to detect,
   false alarms per hour overall and on episodes with a normal moshpit (DD §8 main metric).
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.data.synth_windows import EPOCH0, WindowNoise, label_windows

TYPES = ("fallen_person", "fight", "moshpit_incident", "intrusion", "critical_density")
EVENT_TO_TYPE = {"fallen_person": "fallen_person", "fight": "fight", "flight_from_point": "fight",
                 "moshpit_incident": "moshpit_incident", "intrusion": "intrusion",
                 "critical_density": "critical_density"}   # moshpit_normal is a negative


@dataclass(frozen=True)
class EvalConfig:
    window_s: float | None = None     # None: the analyzer's own window_s
    rate_hz: float = 2.0              # how often the host calls the analyzer
    fps: float = 5.0
    drop: float = 0.2
    noise: WindowNoise = field(default_factory=WindowNoise)
    seed: int = 0
    split: str | None = None          # None: every episode folder
    persist_s: dict[str, float] = field(default_factory=lambda: {  # as services/central Params
        "fallen_person": 1.0, "fight": 1.0, "critical_density": 1.0, "moshpit_incident": 1.0,
        "intrusion": 2.0, "smoke_fire": 2.0})
    max_gap_s: float = 2.5
    same_place_m: float = 5.0
    grace_s: float = 5.0              # an alarm this long after an event ends still counts
    match_m: float = 3.0              # location match when track ids do not tell


@dataclass(frozen=True)
class Detection:
    episode_id: str
    sensor_id: str
    t: float                          # seconds from the episode start (window end)
    type: str
    ground: tuple[float, float]
    track_ids: tuple[int, ...]


@dataclass(frozen=True)
class Alarm:
    episode_id: str
    sensor_id: str
    type: str
    t_first: float
    t_raised: float
    t_last: float
    ground: tuple[float, float]
    track_ids: tuple[int, ...]


@dataclass(frozen=True)
class GroundTruth:
    episode_id: str
    sensor_id: str
    type: str                         # the episode's event type
    t_start: float
    t_end: float
    person_ids: tuple[int, ...]
    center: tuple[float, float] | None = None
    radius_m: float | None = None


@dataclass(frozen=True)
class TypeScore:
    type: str
    events: int
    detected: int
    alarms: int
    true_alarms: int
    time_to_detect_s: list[float]
    hours: float
    normal_moshpit_hours: float
    false_alarms_per_h: float
    false_alarms_per_h_normal_moshpit: float | None

    @property
    def recall(self) -> float | None:
        return self.detected / self.events if self.events else None

    @property
    def precision(self) -> float | None:
        return self.true_alarms / self.alarms if self.alarms else None


def alarms_from(detections: list[Detection], cfg: EvalConfig) -> list[Alarm]:
    """The central's single-sensor raising rule (services/central flow.py, architecture §6.4).

    A detection near an open alarm of the same type (within same_place_m) attaches to it.
    Otherwise it extends a run (same type, within same_place_m of the run's last detection,
    gap <= max_gap_s), and a run raises an alarm once it has lasted persist_s for its type.
    With no operator in the loop, an alarm stays open to the end of its episode, so a
    repeat at the same spot is the same alarm (the 60 s quiet time after closing never
    applies). Two-source confirmation is out of scope: one sensor is scored at a time.
    """
    open_alarms: dict[tuple, list[dict]] = defaultdict(list)
    runs: dict[tuple, list[list[Detection]]] = defaultdict(list)
    for d in sorted(detections, key=lambda d: d.t):
        key = (d.episode_id, d.sensor_id, d.type)
        near = [a for a in open_alarms[key] if math.dist(d.ground, a["ground"]) <= cfg.same_place_m]
        if near:
            a = min(near, key=lambda a: math.dist(d.ground, a["ground"]))
            a["t_last"], a["ground"] = d.t, d.ground
            a["ids"].update(d.track_ids)
            continue
        live = [r for r in runs[key] if d.t - r[-1].t <= cfg.max_gap_s
                and math.dist(d.ground, r[-1].ground) <= cfg.same_place_m]
        if live:
            run = min(live, key=lambda r: math.dist(d.ground, r[-1].ground))
            run.append(d)
        else:
            run = [d]
            runs[key].append(run)
        if d.t - run[0].t >= cfg.persist_s.get(d.type, 1.0) - 1e-9:
            runs[key].remove(run)
            open_alarms[key].append({"t_first": run[0].t, "t_raised": d.t, "t_last": d.t,
                                     "ground": d.ground, "raised_at": d.ground,
                                     "ids": {i for x in run for i in x.track_ids}})
    alarms = [Alarm(ep, cam, kind, a["t_first"], a["t_raised"], a["t_last"], a["raised_at"],
                    tuple(sorted(a["ids"])))
              for (ep, cam, kind), als in open_alarms.items() for a in als]
    return sorted(alarms, key=lambda a: (a.episode_id, a.sensor_id, a.t_raised))


def _matches(a: Alarm, g: GroundTruth, cfg: EvalConfig) -> bool:
    if (a.episode_id, a.sensor_id) != (g.episode_id, g.sensor_id):
        return False
    if not g.t_start <= a.t_raised <= g.t_end + cfg.grace_s:
        return False
    if set(a.track_ids) & set(g.person_ids):
        return True
    return g.center is not None and math.dist(a.ground, g.center) <= (g.radius_m or 0.0) + cfg.match_m


def score(alarms: list[Alarm], truths: list[GroundTruth], hours: dict[tuple[str, str], float],
          normal_moshpit_hours: dict[tuple[str, str], float], cfg: EvalConfig) -> dict[str, TypeScore]:
    total_h = sum(hours.values())
    normal_h = sum(normal_moshpit_hours.values())
    out = {}
    for kind in TYPES:
        gs = [g for g in truths if EVENT_TO_TYPE.get(g.type) == kind]
        als = [a for a in alarms if a.type == kind]
        ttd = []
        for g in gs:
            hits = [a.t_raised - g.t_start for a in als if _matches(a, g, cfg)]
            if hits:
                ttd.append(round(min(hits), 2))
        false = [a for a in als if not any(_matches(a, g, cfg) for g in gs)]
        false_normal = [a for a in false if (a.episode_id, a.sensor_id) in normal_moshpit_hours]
        out[kind] = TypeScore(
            type=kind, events=len(gs), detected=len(ttd), alarms=len(als),
            true_alarms=len(als) - len(false), time_to_detect_s=ttd,
            hours=round(total_h, 4), normal_moshpit_hours=round(normal_h, 4),
            false_alarms_per_h=len(false) / total_h if total_h else 0.0,
            false_alarms_per_h_normal_moshpit=len(false_normal) / normal_h if normal_h else None)
    return out


def evaluate(ds: SynthDataset, analyzer, cfg: EvalConfig = EvalConfig()) -> dict[str, TypeScore]:
    """Run one analyzer over a dataset's label windows and score its alarms."""
    window_s = cfg.window_s or analyzer.window_s
    detections, truths, hours, normal_h = [], [], {}, {}
    for n, ep_id in enumerate(ds.episode_ids(cfg.split)):
        ep = ds.episode(ep_id)
        for cam in ep.cameras:
            key = (ep_id, cam.sensor_id)
            lines = ds.labels(ep_id, cam.sensor_id)
            windows = label_windows(ds, ep_id, cam.sensor_id, window_s, 1.0 / cfg.rate_hz, cfg.fps,
                                    cfg.drop, cfg.noise, seed=cfg.seed * 1000 + n)
            windows = [w for w in windows if w.frames]
            if not windows:
                continue
            t_first = windows[0].frames[-1].ts - EPOCH0
            hours[key] = (lines[-1].t - t_first) / 3600
            if any(e.type == "moshpit_normal" for e in ep.events):
                normal_h[key] = hours[key]
            for w in windows:
                t = round(w.frames[-1].ts - EPOCH0, 3)
                out = analyzer.analyze(w, None)
                for c in out.candidates:
                    detections.append(Detection(ep_id, cam.sensor_id, t, getattr(c.type, "value", c.type),
                                                c.ground, tuple(c.track_ids)))
                for a in out.activities:
                    if a.state == "incident":
                        detections.append(Detection(ep_id, cam.sensor_id, t, "moshpit_incident",
                                                    a.center, ()))
            truths += _truths(ep, cam.sensor_id, lines)
    return score(alarms_from(detections, cfg), truths, hours, normal_h, cfg)


def _truths(ep, sensor_id: str, lines) -> list[GroundTruth]:
    out = []
    for e in ep.events:
        if e.type not in EVENT_TO_TYPE:
            continue
        t_end = e.t_end if e.t_end is not None else ep.duration_s
        ids = tuple(e.person_ids)
        seen = not ids or any(p.pid in ids for line in lines if e.t_start <= line.t <= t_end
                              for p in line.people)
        if seen:                       # an event this camera never sees is not its miss
            out.append(GroundTruth(ep.episode_id, sensor_id, e.type, e.t_start, t_end, ids,
                                   tuple(e.center) if e.center else None, e.radius_m))
    return out


def report_rows(name: str, scores: dict[str, TypeScore]) -> list[dict]:
    """One flat row per incident type, for JSONL and docs/results.md."""
    rows = []
    for s in scores.values():
        ttd = sorted(s.time_to_detect_s)
        rows.append({
            "analyzer": name, "type": s.type, "events": s.events, "detected": s.detected,
            "recall": None if s.recall is None else round(s.recall, 3),
            "alarms": s.alarms,
            "precision": None if s.precision is None else round(s.precision, 3),
            "ttd_median_s": ttd[len(ttd) // 2] if ttd else None,
            "ttd_max_s": ttd[-1] if ttd else None,
            "false_alarms_per_h": round(s.false_alarms_per_h, 2),
            "false_alarms_per_h_normal_moshpit": None if s.false_alarms_per_h_normal_moshpit is None
            else round(s.false_alarms_per_h_normal_moshpit, 2),
            "hours": s.hours, "normal_moshpit_hours": s.normal_moshpit_hours,
        })
    return rows
