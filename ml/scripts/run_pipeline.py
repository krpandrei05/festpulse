"""Run the whole chain in one process: episode -> perception -> analyzers -> central -> terminal.

    # replay an episode from its images (detector + ByteTrack + projection)
    python ml/scripts/run_pipeline.py contracts/dataset-sample --episode ep-0001

    # replay from the labels' boxes instead of a detector (a perfect detector; every
    # label frame, not only those with an image: useful for long clips)
    python ml/scripts/run_pipeline.py <dataset> --episode ep-0007 --source labels

    # live: follow an episode folder while the simulator writes it (§11 layout,
    # labels.jsonl lines appended, frames/NNNNNN.jpg written before their line)
    python ml/scripts/run_pipeline.py --live <episode folder> --idle-s 10

Central is Andrei's `services/central` (fp_central), used as a library: AnalyzerHost runs
the analyzers at 2 Hz on per-sensor SensorWindows, IncidentFlow raises and publishes
incidents. Nothing goes over MQTT; time is the data's own (episode t), so a replay runs as
fast as the CPU allows. Every published incident and alert is printed; an audit log is
written if --audit is given.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import itertools
import json
import statistics
import sys
import threading
import time

import numpy as np
from collections import Counter, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

REPO = Path(__file__).resolve().parents[2]
try:
    import fp_central  # noqa: F401
except ImportError:                      # not installed: use the repo's copy, read-only
    sys.path.insert(0, str(REPO / "services" / "central"))

from fp_central.audit import AuditLog                                     # noqa: E402
from fp_central.config import Site, Zone, load_procedures, load_teams     # noqa: E402
from fp_central.flow import IncidentFlow                                  # noqa: E402
from fp_central.host import AnalyzerHost, load_analyzers                  # noqa: E402
from fp_contracts.dataset import Episode, LabelLine                       # noqa: E402
from fp_contracts.messages import Command                                 # noqa: E402
from fp_contracts.ml import Box, FrameObs, SensorWindow, StageContext     # noqa: E402

from festpulse_ml.data.synth import SynthDataset                          # noqa: E402
from festpulse_ml.data.synth_windows import EPOCH0                        # noqa: E402
from festpulse_ml.perception.bridge import Perception, Tracker, episode_camera  # noqa: E402
from festpulse_ml.perception.ground_tracker import GroundTracker  # noqa: E402
from festpulse_ml.perception.ground_map import GroundMapper, footprint_bounds  # noqa: E402
from festpulse_ml.perception.posture import PostureRule                   # noqa: E402
from festpulse_ml.registry import load as load_analyzer                   # noqa: E402

DEFAULT_ANALYZERS = "lying-persistence@1,asym-motion@1,cyclic-motion@1,density-threshold@1"
FPS_WINDOW_S = 5.0          # fps per sensor is measured over this much data time
CROP_RADIUS_M = 4.0         # the crop shows the person nearest the incident, within this
DEFAULT_WEIGHTS = REPO / "ml" / "models" / "fp-person-det" / "0.1.0" / "weights.pt"
KEEP_S = 15.0                            # longest analyzer window kept per sensor
MOTION_ANALYZERS = ("asym-motion", "cyclic-motion")   # per-track motion: need stable ids
MOTION_KINDS = ("drone", "tethered", "free")         # camera kinds they run on by default
STEP_S = 0.5                             # the host calls sensor analyzers at 2 Hz


def _v(x) -> str:
    return getattr(x, "value", x)


@dataclass(frozen=True)
class Step:
    """One camera frame as the runner sees it."""
    sensor_id: str
    line: LabelLine
    image: Path | None


# --- sources ---------------------------------------------------------------------------------

def replay(ds: SynthDataset, episode_id: str, sensors: list[str], source: str) -> Iterator[Step]:
    """Every camera's frames of one episode, in time order."""
    steps = []
    for s in sensors:
        for line in ds.labels(episode_id, s):
            if source == "images" and not line.has_image:
                continue
            image = ds.image_path(episode_id, s, line.frame_idx) if line.has_image else None
            steps.append(Step(s, line, image))
    return iter(sorted(steps, key=lambda st: (st.line.t, st.sensor_id)))


def follow(folder: Path, sensors: list[str], source: str, poll_s: float = 0.2,
           idle_s: float | None = 10.0) -> Iterator[Step]:
    """Live: new labels.jsonl lines as the simulator appends them; stops after idle_s quiet
    (None: never stops, waits through any pause)."""
    offsets = {s: 0 for s in sensors}
    pending = {s: "" for s in sensors}
    quiet_since = time.monotonic()
    while idle_s is None or time.monotonic() - quiet_since < idle_s:
        got = False
        for s in sensors:
            path = folder / "cams" / s / "labels.jsonl"
            if not path.exists():
                continue
            with path.open(encoding="utf-8") as f:
                f.seek(offsets[s])
                chunk = f.read()
                offsets[s] = f.tell()
            pending[s] += chunk
            *lines, pending[s] = pending[s].split("\n")      # keep a half-written last line
            for raw in filter(None, lines):
                line = LabelLine.model_validate_json(raw)
                if source == "images" and not line.has_image:
                    continue
                image = folder / "cams" / s / "frames" / f"{line.frame_idx:06d}.jpg"
                if source == "images":
                    for _ in range(25):                       # the frame may land just after
                        if image.exists():
                            break
                        time.sleep(0.02)
                    if not image.exists():
                        continue
                got = True
                yield Step(s, line, image if image.exists() else None)
        if got:
            quiet_since = time.monotonic()
        else:
            time.sleep(poll_s)


# --- the chain -------------------------------------------------------------------------------

def label_detector(conf: float = 0.9, identities: bool = False) -> Callable:
    """Detector stand-in: the label boxes of the frame, as upright persons (posture is
    decided by the bridge's box-shape rule, as for a real detector). With identities, each
    box comes with the simulator's person id, for `OracleTracker`."""
    def detect(step: Step) -> list:
        boxes = [Box(*p.bbox, conf=conf, cls="person") for p in step.line.people]
        return list(zip([p.pid for p in step.line.people], boxes)) if identities else boxes
    return detect


class OracleTracker:
    """Track ids straight from the simulator (synthetic scenarios only): perfect identity,
    so the analyzers are judged without tracker id switches. Real images use ByteTrack."""

    def update(self, tracked: list) -> list:
        return list(tracked)


def image_detector(weights: Path, imgsz: int, cache_dir: Path | None = None,
                   episode_dir: Path | None = None, sensor: str | None = None,
                   max_det: int = 1000) -> Callable:
    """fp-person-det on a step's image. With cache_dir, detections are read from / written to
    <cache_dir>/<episode>-<episode.json hash>/<sensor>-<imgsz>-<weights hash>.jsonl, one line
    per frame, so the detector runs once per recording, camera, input size and weights; the
    model is loaded only on a cache miss."""
    model = None

    def run(step: Step) -> list[Box]:
        nonlocal model
        if model is None:
            from festpulse_ml.perception.bridge import UltralyticsDetector
            model = UltralyticsDetector(str(weights), imgsz=imgsz, max_det=max_det)
        return model(str(step.image))
    if cache_dir is None:
        return run
    path = detection_cache_path(cache_dir, episode_dir, sensor, imgsz, weights)
    cached: dict[int, list[Box]] = {}
    if path.exists():
        for raw in path.read_text(encoding="utf-8").splitlines():
            if raw.strip():
                row = json.loads(raw)
                cached[row["frame_idx"]] = [Box(*b[:4], conf=b[4], cls=b[5]) for b in row["boxes"]]
    path.parent.mkdir(parents=True, exist_ok=True)

    def detect(step: Step) -> list[Box]:
        k = step.line.frame_idx
        if k not in cached:
            cached[k] = run(step)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"frame_idx": k, "boxes": [[round(b.x1, 2), round(b.y1, 2), round(b.x2, 2),
                                                               round(b.y2, 2), round(b.conf, 4), b.cls]
                                                              for b in cached[k]]}) + "\n")
        return cached[k]
    return detect


@functools.lru_cache(maxsize=None)
def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def detection_cache_path(cache_dir: Path, episode_dir: Path, sensor: str, imgsz: int, weights: Path) -> Path:
    ep = Path(episode_dir)
    return (Path(cache_dir) / f"{ep.name}-{_sha(ep / 'episode.json')[:10]}"
            / f"{sensor}-{imgsz}-{_sha(Path(weights))[:12]}.jsonl")


class Pipeline:
    """Perception per sensor, then central's host and flow, driven by data time.

    activities: analyzers whose ActivityOut (moshpit state) is kept for the screen; central's
    host drops activities, so this is a stopgap until Andrei decides where they go.
    stage: t (episode seconds) -> StageContext, given to the analyzers (stagectx stand-in).
    Thread-safe: feed, command and snapshot may come from different threads.
    """

    def __init__(self, episode: Episode, detectors: dict[str, Callable], analyzers: str,
                 audit: Path | None = None, posture: PostureRule | None = None,
                 echo: Callable[[str], None] = print, activities: str = "",
                 stage: Callable[[float], StageContext | None] | None = None,
                 oracle_ids: bool = False, motion_kinds: tuple[str, ...] | None = MOTION_KINDS,
                 tracker: str = "ground", fall_source: str = "shape"):
        """motion_kinds: camera kinds that asym-motion and cyclic-motion run on (None: all).
        From a low fixed camera over a dense crowd, boxes of people one behind the other
        overlap and ByteTrack swaps ids, which those rules read as fights and pits; a drone
        looks down steeply enough to keep people apart. Other analyzers run on every camera."""
        self.episode, self.echo, self.stage = episode, echo, stage
        self.motion_kinds = motion_kinds
        self.lock = threading.RLock()
        self.activity_analyzers = [load_analyzer(r) for r in activities.split(",") if r.strip()]
        self.activities: dict[str, list] = {}
        self.latest: dict[str, FrameObs] = {}
        self.camera_now: dict = {}
        self.latest_image: dict[str, Path | None] = {}
        self.mapper: GroundMapper | None = None
        self.grids: deque = deque()
        self.now: float | None = None
        self._requests = itertools.count(1)
        self.cams = {c.sensor_id: c for c in episode.cameras}
        counter = itertools.count(1)
        new_id = lambda prefix: f"{prefix}-{next(counter)}"            # noqa: E731
        refs = [r.strip() for r in analyzers.split(",") if r.strip()]
        motion = [r for r in refs if r.split("@")[0] in MOTION_ANALYZERS]
        other = [r for r in refs if r not in motion]
        self.host = AnalyzerHost(load_analyzers(",".join(other)), new_id) if other else None
        self.motion_host = AnalyzerHost(load_analyzers(",".join(motion)), new_id) if motion else None
        zone = episode.zone
        self.flow = IncidentFlow(Site({zone: Zone(zone)}), load_teams(REPO / "config" / "teams.yaml"),
                                 load_procedures(REPO / "config" / "procedures.yaml"), new_id)
        self.audit = AuditLog(audit) if audit else None
        self.perception: dict[str, Perception] = {}
        for s, det in detectors.items():
            # fall_source "g2": person_down is the detector's own class, no box-shape rule
            self.perception[s] = Perception(detector=det,
                                            posture=None if fall_source == "g2" else posture or PostureRule(),
                                            tracker=OracleTracker() if oracle_ids
                                            else GroundTracker() if tracker == "ground" else Tracker())
        self.frames: dict[str, deque[FrameObs]] = {s: deque() for s in detectors}
        self.next_tick: float | None = None
        self.incidents: dict[str, object] = {}
        self.alerts: list = []
        self.candidates: Counter = Counter()
        self.perception_ms: list[float] = []
        # per sensor, for the screen: frame times of the last 5 s, when the newest frame was
        # processed (wall clock) and how long that took, the newest frame that has an image
        self.seen: dict[str, deque[float]] = {s: deque() for s in detectors}
        self.done_at: dict[str, tuple[float, float]] = {}
        self.last_with_image: dict[str, tuple[Path, FrameObs]] = {}
        self.crops: dict[str, dict] = {}            # incident id -> the drone view that raised it

    def feed(self, step: Step) -> None:
        with self.lock:
            self._feed(step)

    def _feed(self, step: Step) -> None:
        ts = EPOCH0 + step.line.t
        while self.next_tick is not None and ts > self.next_tick:   # catch up on 2 Hz ticks
            self._tick(self.next_tick)
            self.next_tick += STEP_S
        start = time.perf_counter()
        cam = episode_camera(self.cams[step.sensor_id], step.line.pose)
        self.camera_now[step.sensor_id] = cam
        obs = self.perception[step.sensor_id].observe(step, ts, step.line.frame_idx, cam)
        took_ms = (time.perf_counter() - start) * 1000
        self.perception_ms.append(took_ms)
        self.latest[step.sensor_id] = obs
        self.latest_image[step.sensor_id] = step.image
        self.done_at[step.sensor_id] = (time.time(), took_ms)
        if step.image is not None:
            self.last_with_image[step.sensor_id] = (step.image, obs)
        seen = self.seen[step.sensor_id]
        seen.append(ts)
        while seen and ts - seen[0] > FPS_WINDOW_S:
            seen.popleft()
        q = self.frames[step.sensor_id]
        q.append(obs)
        while q and ts - q[0].ts > KEEP_S:
            q.popleft()
        if self.next_tick is None:
            self.next_tick = ts

    def finish(self) -> None:
        with self.lock:
            if self.next_tick is not None:
                self._tick(self.next_tick)

    def _windows(self, now: float) -> list[SensorWindow]:
        out = []
        for s, q in self.frames.items():
            frames = [f for f in q if f.ts <= now + 1e-6]
            if frames:
                cam = self.cams[s]
                out.append(SensorWindow(s, self.episode.zone, cam.modality, cam.height_m,
                                        (cam.width, cam.height), frames))
        return out

    def _tick(self, now: float) -> None:
        now_ms = round(now * 1000)
        self.now = now
        ctx = self.stage(now - EPOCH0) if self.stage else None
        stages = {self.episode.zone: ctx} if ctx else None
        windows = self._windows(now)
        motion_windows = [w for w in windows if self.motion_kinds is None
                          or self.cams[w.sensor_id].kind in self.motion_kinds]
        acts: dict[str, list] = {}                      # every activity analyzer's, per sensor
        for a in self.activity_analyzers:
            for w in motion_windows:
                seen = [f for f in w.frames if w.frames[-1].ts - f.ts <= a.window_s]
                acts.setdefault(w.sensor_id, []).extend(a.analyze(
                    SensorWindow(w.sensor_id, w.zone_id, w.modality, w.camera_height_m,
                                 w.image_size, seen), ctx).activities)
        if self.activity_analyzers:
            self.activities.update(acts)
        grids = self._ground_map(now)
        out = []
        if self.host:
            out += self.host.run(now_ms, windows=windows, grids=grids, stages=stages)
        if self.motion_host:
            out += self.motion_host.run(now_ms, windows=motion_windows, grids=None, stages=stages)
        for c in out:
            self.candidates[(c.analyzer, c.type)] += 1
            self._show(self.flow.candidate(c, now_ms), now)
        self._show(self.flow.tick(now_ms), now)

    def _ground_map(self, now: float) -> dict | None:
        """The zone's ground-map history (stand-in for central's fusion step)."""
        if not self.camera_now:
            return None
        if self.mapper is None:
            views = [(c, self.cams[s].width, self.cams[s].height) for s, c in self.camera_now.items()]
            self.mapper = GroundMapper(self.episode.zone, footprint_bounds(views))
        coverage = {s: self.mapper.coverage(c, self.cams[s].width, self.cams[s].height)
                    for s, c in self.camera_now.items()}
        frames = {s: [f for f in q if f.ts <= now + 1e-6] for s, q in self.frames.items()}
        self.grids.append(self.mapper.grid(now, frames, coverage))
        while self.grids and now - self.grids[0].ts > KEEP_S + 5:
            self.grids.popleft()
        return {self.episode.zone: list(self.grids)}

    def command(self, cmd: str, incident_id: str, user: str = "operator", actor: dict | None = None,
                **args) -> str | None:
        """A command to central, by the operator (role control) unless `actor` names a field team
        ({"role": "medic", "team_id": "medic-1"}); returns the rejection, if any."""
        with self.lock:
            if self.now is None:
                return "no data yet"
            now_ms = round(self.now * 1000)
            who = {"role": "control", "user": user} if actor is None else {**actor, "user": user}
            c = Command(v=1, ts=now_ms, request_id=f"req-{next(self._requests)}",
                        client_id="control-demo" if actor is None else f"field-{actor.get('team_id')}",
                        incident_id=incident_id, cmd=cmd, args=args, actor=who)
            out = self.flow.command(c, now_ms)
            self._show(out, self.now)
            return out.errors[0][1].error if out.errors else None

    def snapshot(self) -> dict:
        """What the control screen shows, as plain JSON."""
        with self.lock:
            t = None if self.now is None else round(self.now - EPOCH0, 2)
            people = [{"sensor": s, "id": tr.track_id, "x": tr.ground[0], "y": tr.ground[1],
                       "down": tr.box.cls == "person_down", "sigma": tr.sigma_m}
                      for s, obs in self.latest.items() for tr in obs.tracks if tr.ground]
            cams = []
            for s, obs in self.latest.items():
                cam = self.cams[s]
                seen = self.seen.get(s) or ()
                span = seen[-1] - seen[0] if len(seen) > 1 else 0.0
                done, took = self.done_at.get(s, (None, 0.0))
                age_ms = None if done is None else (time.time() - done) * 1000
                cams.append({"sensor": s, "kind": cam.kind, "modality": cam.modality,
                             "fps": round((len(seen) - 1) / span, 1) if span > 0 else None,
                             "age_ms": None if age_ms is None else round(age_ms),
                             "latency_ms": None if age_ms is None else round(age_ms + took),
                             "width": cam.width, "height": cam.height,
                             "image": self.latest_image.get(s) is not None, "frame_id": obs.frame_id,
                             "boxes": [[round(t.box.x1), round(t.box.y1), round(t.box.x2), round(t.box.y2),
                                        int(t.box.cls == "person_down")] for t in obs.tracks]})
            incidents = [{"id": i.incident_id, "type": _v(i.type), "level": i.level, "state": i.state,
                          "raised_by": i.raised_by, "x": i.location.ground[0], "y": i.location.ground[1],
                          "sigma": i.location.sigma_m, "sources": [x.sensor_id for x in i.sources],
                          "t_first": round(i.timeline[0].ts / 1000 - EPOCH0, 1) if i.timeline else None,
                          "timeline": [{"state": e.state, "t": round(e.ts / 1000 - EPOCH0, 1),
                                        "role": e.actor.role} for e in i.timeline],
                          "teams": [a.team_id for a in i.assignments],
                          "crop": {k: v for k, v in self.crops[i.incident_id].items() if k != "image"}
                          if i.incident_id in self.crops else None}
                         for i in self.incidents.values()]
            alerts = [{"id": a.alert_id, "incident_id": a.incident_id, "role": a.role, "level": a.level,
                       "title": a.title, "kind": a.kind, "t": round(a.ts / 1000 - EPOCH0, 1)}
                      for a in self.alerts[-20:]]
            moshpits = [{"sensor": s, "state": a.state, "conf": a.conf, "x": a.center[0],
                         "y": a.center[1], "r": a.radius_m}
                        for s, acts in self.activities.items() for a in acts if a.kind == "moshpit"]
            density = []
            if self.grids:
                g = self.grids[-1]
                for (r, c), d in np.ndenumerate(g.density):
                    if np.isfinite(d) and d >= 1.0:
                        density.append({"x": g.origin[0] + c * g.cell_m, "y": g.origin[1] + r * g.cell_m,
                                        "size": g.cell_m, "d": round(float(d), 2)})
            ctx = self.stage(t) if (self.stage and t is not None) else None
            stage = None if ctx is None else {
                "phase": ctx.phase, "readiness": ctx.readiness, "time_to_drop_s": ctx.time_to_drop_s,
                "since_drop_s": ctx.since_drop_s, "energy": ctx.energy, "bpm": ctx.bpm}
            return {"t": t, "zone": self.episode.zone, "episode": self.episode.episode_id,
                    "people": people, "cameras": cams, "incidents": incidents, "alerts": alerts,
                    "moshpits": moshpits, "stage": stage, "density": density,
                    "perf": {"frames": len(self.perception_ms),
                             "perception_ms_p50": round(statistics.median(self.perception_ms[-50:]), 1)
                             if self.perception_ms else None}}

    def _crop_at_detection(self, inc, now: float) -> dict | None:
        """The image and box of the person the incident is about, as one camera saw them when it
        was raised: a drone among its sources first, else any camera with an image."""
        sources = [x.sensor_id for x in inc.sources]
        order = sorted(self.last_with_image, key=lambda s: (s not in sources, self.cams[s].kind == "fixed"))
        gx, gy = inc.location.ground
        for s in order:
            image, obs = self.last_with_image[s]
            near = [t for t in obs.tracks if t.ground is not None
                    and (t.ground[0] - gx) ** 2 + (t.ground[1] - gy) ** 2 <= CROP_RADIUS_M ** 2]
            if not near:
                continue
            best = min(near, key=lambda t: (t.box.cls != "person_down",
                                            (t.ground[0] - gx) ** 2 + (t.ground[1] - gy) ** 2))
            b = best.box
            return {"sensor": s, "image": str(image), "frame_id": obs.frame_id,
                    "t": round(now - EPOCH0, 1), "box": [round(b.x1), round(b.y1), round(b.x2), round(b.y2)]}
        return None

    def _show(self, out, now: float) -> None:
        t = now - EPOCH0
        for inc in out.incidents:
            new = inc.incident_id not in self.incidents
            self.incidents[inc.incident_id] = inc
            if new:
                crop = self._crop_at_detection(inc, now)
                if crop:
                    self.crops[inc.incident_id] = crop
            g = inc.location.ground
            self.echo(f"[t={t:6.1f}s] {'NEW    ' if new else 'UPDATE '} {inc.incident_id} {_v(inc.type)} "
                      f"level={inc.level} state={inc.state} raised_by={inc.raised_by} "
                      f"at ({g[0]:.1f}, {g[1]:.1f}) ±{inc.location.sigma_m:.1f} m, "
                      f"sources={[s.sensor_id for s in inc.sources]}")
        for a in out.alerts:
            self.alerts.append(a)
            self.echo(f"[t={t:6.1f}s] ALERT   {a.kind} -> {a.role} ({a.zone}): {a.title} [{a.level}]")
        for entry in out.audit:
            if self.audit:
                self.audit.append(entry)


def run(steps: Iterator[Step], pipeline: Pipeline) -> Pipeline:
    for step in steps:
        pipeline.feed(step)
    pipeline.finish()
    return pipeline


def summary(p: Pipeline, n_steps: int) -> str:
    ms = sorted(p.perception_ms)
    lines = [f"\n{n_steps} frames; perception {statistics.median(ms):.1f} ms/frame median" if ms
             else "\nno frames", "candidates: " + (", ".join(f"{a} {t}: {n}" for (a, t), n in
                                                     sorted(p.candidates.items())) or "none"),
             f"incidents: {len(p.incidents)}, alerts: {len(p.alerts)}"]
    for inc in p.incidents.values():
        lines.append(f"  {inc.incident_id} {_v(inc.type)} {inc.level} {inc.state} at "
                     f"({inc.location.ground[0]:.1f}, {inc.location.ground[1]:.1f})")
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dataset", nargs="?", help="§11 dataset root (replay)")
    p.add_argument("--episode", help="episode id (replay)")
    p.add_argument("--live", type=Path, help="episode folder to follow while it is written")
    p.add_argument("--idle-s", type=float, default=10.0, help="live: stop after this long without frames")
    p.add_argument("--source", choices=("images", "labels"), default="images")
    p.add_argument("--sensors", help="comma-separated; default every camera of the episode")
    p.add_argument("--analyzers", default=DEFAULT_ANALYZERS)
    p.add_argument("--motion-kinds", default="drone,tethered,free",
                   help="camera kinds asym-motion and cyclic-motion run on, or 'all'")
    p.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    p.add_argument("--imgsz-fixed", type=int, default=640)
    p.add_argument("--imgsz-drone", type=int, default=1280)
    p.add_argument("--aspect-min", type=float, default=PostureRule.aspect_min)
    p.add_argument("--across-min-m", type=float, default=PostureRule.across_min_m)
    p.add_argument("--along-min-m", type=float, default=PostureRule.along_min_m)
    p.add_argument("--audit", type=Path, help="write central's audit log here")
    args = p.parse_args()

    if args.live:
        episode = Episode.model_validate_json((args.live / "episode.json").read_text(encoding="utf-8"))
    elif args.dataset and args.episode:
        ds = SynthDataset(args.dataset)
        episode = ds.episode(args.episode)
    else:
        p.error("give a dataset and --episode, or --live <episode folder>")
    sensors = args.sensors.split(",") if args.sensors else [c.sensor_id for c in episode.cameras]
    kinds = {c.sensor_id: c.kind for c in episode.cameras}
    if args.source == "labels":
        detectors = {s: label_detector() for s in sensors}
    else:
        detectors = {s: image_detector(args.weights, args.imgsz_drone if kinds[s] == "drone"
                                       else args.imgsz_fixed) for s in sensors}
    posture = PostureRule(aspect_min=args.aspect_min, across_min_m=args.across_min_m,
                          along_min_m=args.along_min_m)
    kinds = None if args.motion_kinds == "all" else tuple(k.strip() for k in args.motion_kinds.split(","))
    pipeline = Pipeline(episode, detectors, args.analyzers, args.audit, posture, motion_kinds=kinds)
    print(f"episode {episode.episode_id} zone {episode.zone}, sensors {sensors}, source {args.source}, "
          f"analyzers {args.analyzers}" + (f", following {args.live}" if args.live else ""))
    steps = (follow(args.live, sensors, args.source, idle_s=args.idle_s) if args.live
             else replay(ds, args.episode, sensors, args.source))
    counted = []
    run((counted.append(1) or s for s in steps), pipeline)
    print(summary(pipeline, len(counted)))


if __name__ == "__main__":
    main()
