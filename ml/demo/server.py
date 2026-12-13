"""Control-screen demo server: the pipeline runner's state over a websocket, and the page.

    ml/.venv/bin/python ml/demo/server.py --demo                 # synthetic pit episode
    ml/.venv/bin/python ml/demo/server.py contracts/dataset-sample --episode ep-0001
    ml/.venv/bin/python ml/demo/server.py --live <episode folder>
    # then open http://localhost:8765/

The page receives a state snapshot several times a second (people with positions,
incidents, alerts, moshpit state, stage context) and sends operator commands
({"cmd": "confirm" | "dismiss" | "resolve", "incident_id": ...}) that go to central's
IncidentFlow as role control: the operator confirms, the runner never does.

A stopgap until the Control app (apps/) and MQTT exist; moshpit state comes straight
from cyclic-motion because central does not forward activities yet.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

from websockets.asyncio.server import broadcast, serve
from websockets.datastructures import Headers
from websockets.http11 import Response

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(REPO / "ml" / "scripts"), str(REPO / "ml")]

import run_pipeline as rp                                          # noqa: E402
from demo.scenario import write_demo                               # noqa: E402
from demo.site import DemoSite                                     # noqa: E402
from demo.stage import CueStage                                    # noqa: E402
from fp_contracts.dataset import Episode                           # noqa: E402

from festpulse_ml.data.synth import SynthDataset                   # noqa: E402
from festpulse_ml.perception.posture import PostureRule            # noqa: E402

COMMANDS = ("confirm", "dismiss", "resolve")
# The field phone (apps/field-web, at /field) sends its team's steps with an "actor"; central's
# IncidentFlow decides who may do what (architecture §7.6).
FIELD_COMMANDS = ("ack", "en_route", "on_scene", "resolve")
FIELD_ROLES = ("medic", "security", "steward", "fire")
FIELD_PAGE = REPO / "apps" / "field-web" / "index.html"


def field_actor(msg: dict) -> dict | None:
    """The field team a command comes from, or None for the control screen."""
    actor = msg.get("actor")
    if actor is None:
        return None
    if not isinstance(actor, dict) or actor.get("role") not in FIELD_ROLES or not isinstance(actor.get("team_id"), str):
        raise ValueError(f"bad actor {actor!r}")
    if msg.get("cmd") not in FIELD_COMMANDS:
        raise ValueError(f"{msg.get('cmd')!r} is not a field command")
    return {"role": actor["role"], "team_id": actor["team_id"]}


def dispatch_proposed(pipeline, site: DemoSite | None, incident_id: str, user: str) -> str | None:
    """Dispatch the team the control card proposes ("Ambulance (main gate) · 35 s") right after
    the operator confirms: the confirm accepts the proposal, so the phone gets the alert."""
    if site is None:
        return None
    snap = pipeline.snapshot()
    open_ = [i for i in snap["incidents"] if i["state"] not in ("resolved", "handed_over", "dismissed")]
    r = site.assign(open_, snap["zone"], pipeline.grids[-1] if pipeline.grids else None).get(incident_id)
    return None if r is None else pipeline.command("dispatch", incident_id, user=user, team_id=r.team_id)


def sensor_names(path: Path = REPO / "config" / "sensors.yaml") -> dict[str, str]:
    """Screen names: \"Drone T1\" for a drone's camera, the id for the rest."""
    import yaml
    try:
        sensors = yaml.safe_load(path.read_text(encoding="utf-8"))["sensors"]
    except (OSError, KeyError, TypeError):
        return {}
    return {x["id"]: "Drone " + x["drone"].removeprefix("drone-").upper() if x.get("drone") else x["id"]
            for x in sensors}


SENSOR_NAMES = sensor_names()


class Runner:
    """Feeds the pipeline from a source at the data's own pace (times speed), in a thread."""

    def __init__(self, make_pipeline, make_steps, speed: float, loop: bool):
        self.make_pipeline, self.make_steps, self.speed, self.loop = make_pipeline, make_steps, speed, loop
        self.pipeline = make_pipeline()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while True:
            start_wall, start_t = time.monotonic(), None
            for step in self.make_steps():
                if self.speed > 0:
                    start_t = step.line.t if start_t is None else start_t
                    wait = (step.line.t - start_t) / self.speed - (time.monotonic() - start_wall)
                    if wait > 0:
                        time.sleep(wait)
                self.pipeline.feed(step)
            self.pipeline.finish()
            if not self.loop:
                return
            time.sleep(5.0)
            self.pipeline = self.make_pipeline()


def festival_clock(t: float | None, start_s: int = 23 * 3600 + 30 * 60) -> str | None:
    """Festival time at episode time t (the demo night starts at 23:30)."""
    if t is None:
        return None
    s = int(start_s + t) % 86400
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def moshpit_risk(stage: dict | None) -> str | None:
    """'maximum (drop window)' etc.: the stage's readiness and why."""
    if not stage:
        return None
    why = ("drop window" if stage["phase"] in ("drop", "build_up")
           else "drop coming" if stage["readiness"] == "elevated" else "no drop near")
    return f"{stage['readiness']} ({why})"


def decorate(snap: dict, pipeline, site: DemoSite | None, simulation: bool) -> dict:
    """The pipeline's snapshot plus what only the screen needs."""
    snap["simulation"] = simulation
    for cam in snap.get("cameras", []):
        cam["name"] = SENSOR_NAMES.get(cam["sensor"], cam["sensor"])
    snap["moshpit_risk"] = moshpit_risk(snap.get("stage"))
    if site is None:
        snap["clock"] = festival_clock(snap["t"])
        return snap
    snap["clock"] = site.clock(snap["t"])
    snap["site"] = site.static()
    grid = pipeline.grids[-1] if pipeline.grids else None
    open_ = [i for i in snap["incidents"] if i["state"] not in ("resolved", "handed_over", "dismissed")]
    teams = site.assign(open_, snap["zone"], grid)
    for inc in snap["incidents"]:
        inc["place"] = site.place(inc["x"], inc["y"], snap["zone"])
        r = teams.get(inc["id"])
        inc["responder"] = None if r is None else {"team": r.team_id, "name": r.name, "role": r.role,
                                                     "eta_s": r.eta_s, "path": r.path}
    return snap


def crop_jpeg(crop: dict | None, out_px: int = 256) -> bytes | None:
    """A square crop zoomed on the person of an incident, with a thick red box (docs/ui-brief.md
    §6.4): the box plus a margin, at least 32 px of source, scaled to out_px."""
    if not crop or not Path(crop["image"]).exists():
        return None
    from io import BytesIO
    from PIL import Image, ImageDraw
    img = Image.open(crop["image"]).convert("RGB")
    x1, y1, x2, y2 = crop["box"]
    side = max(32, round(1.8 * max(x2 - x1, y2 - y1)))
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    left = min(max(0, round(cx - side / 2)), max(0, img.width - side))
    top = min(max(0, round(cy - side / 2)), max(0, img.height - side))
    k = out_px / side
    out = img.crop((left, top, left + side, top + side)).resize((out_px, out_px), Image.LANCZOS)
    ImageDraw.Draw(out).rectangle([(x1 - left) * k - 4, (y1 - top) * k - 4, (x2 - left) * k + 4, (y2 - top) * k + 4],
                                  outline=(255, 59, 48), width=max(4, out_px // 40))
    buf = BytesIO()
    out.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def _jpeg(body: bytes) -> Response:
    return Response(200, "OK", Headers({"Content-Type": "image/jpeg", "Content-Length": str(len(body)),
                                        "Cache-Control": "no-store"}), body)


def page_response(path: str, frame: callable = lambda sensor: None,
                  crop: callable = lambda incident_id: None) -> Response | None:
    if path.split("?")[0] == "/ws":
        return None                                                # websocket handshake
    if path.startswith("/crop/"):
        body = crop_jpeg(crop(path.split("?")[0].removeprefix("/crop/")))
        return _jpeg(body) if body else Response(404, "Not Found", Headers({"Content-Length": "0"}), b"")
    if path.startswith("/frame/"):
        image = frame(path.split("?")[0].removeprefix("/frame/"))
        if image is None or not Path(image).exists():
            return Response(404, "Not Found", Headers({"Content-Length": "0"}), b"")
        body = Path(image).read_bytes()
        return Response(200, "OK", Headers({"Content-Type": "image/jpeg", "Content-Length": str(len(body)),
                                            "Cache-Control": "no-store"}), body)
    page = {"/": HERE / "index.html", "/index.html": HERE / "index.html", "/classic": HERE / "classic.html",
            "/field": FIELD_PAGE}.get(path.split("?")[0])
    if page and page.exists():                                     # /classic: the previous screen
        body = page.read_bytes()
        return Response(200, "OK", Headers({"Content-Type": "text/html; charset=utf-8",
                                            "Content-Length": str(len(body)),
                                            "Cache-Control": "no-store"}), body)
    return Response(404, "Not Found", Headers({"Content-Length": "0"}), b"")


async def main_async(runner: Runner, host: str, port: int, site: DemoSite | None = None,
                     simulation: bool = False) -> None:
    clients = set()

    async def handler(ws):
        clients.add(ws)
        try:
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                    actor = field_actor(msg)
                    if actor is None and msg.get("cmd") not in COMMANDS:
                        raise ValueError(f"unknown command {msg.get('cmd')!r}")
                    incident_id, user = str(msg["incident_id"]), str(msg.get("user", "operator"))
                    err = runner.pipeline.command(msg["cmd"], incident_id, user=user, actor=actor)
                    if err is None and msg["cmd"] == "confirm":
                        err = dispatch_proposed(runner.pipeline, site, incident_id, user)
                except (ValueError, KeyError, json.JSONDecodeError) as e:
                    err = str(e)
                await ws.send(json.dumps({"type": "result", "request": msg if isinstance(msg, dict) else None,
                                          "error": err}))
        finally:
            clients.discard(ws)

    async def push():
        while True:
            if clients:
                snap = decorate(runner.pipeline.snapshot(), runner.pipeline, site, simulation)
                broadcast(clients, json.dumps({"type": "state", **snap}))
            await asyncio.sleep(0.2)

    async with serve(handler, host, port,
                     process_request=lambda conn, req: page_response(
                         req.path, lambda s: runner.pipeline.latest_image.get(s),
                         lambda i: runner.pipeline.crops.get(i))):
        print(f"control screen: http://{'localhost' if host in ('0.0.0.0', '127.0.0.1') else host}:{port}/")
        await push()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dataset", nargs="?")
    p.add_argument("--episode")
    p.add_argument("--demo", action="store_true", help="synthetic pit episode (labels, no Unity)")
    p.add_argument("--live", type=Path)
    p.add_argument("--idle-s", type=float, default=None,
                   help="live: stop after this long without frames (default: wait forever)")
    p.add_argument("--source", choices=("images", "labels"), default=None,
                   help="default: labels for --demo, images otherwise")
    p.add_argument("--analyzers", default=rp.DEFAULT_ANALYZERS)
    p.add_argument("--tracker", choices=("ground", "bytetrack"), default="ground",
                   help="track ids from ground points (default) or ByteTrack's box overlap")
    p.add_argument("--motion-kinds", default="drone,tethered,free",
                   help="camera kinds asym-motion and cyclic-motion run on, or 'all'")
    p.add_argument("--weights", type=Path, default=rp.DEFAULT_WEIGHTS)
    p.add_argument("--imgsz", type=int, default=None,
                   help="detector input size for every camera (default: 1280 for drones, 640 otherwise)")
    p.add_argument("--max-det", type=int, default=1000,
                   help="detector boxes kept per image (dense crowd from a drone: 8000; ~10,000 people a frame)")
    p.add_argument("--fall-source", choices=("shape", "g2"), default="shape",
                   help="person_down from the box shape (PostureRule), or the detector's own class "
                        "(g2: fp-person-det 0.2.0-g2f, give its --weights and --imgsz 1280)")
    p.add_argument("--cues", type=Path, default=REPO / "config" / "cues" / "techno-festival.json")
    p.add_argument("--music-offset-s", type=float, default=20.0,
                   help="track position at episode t = 0 (20 s: the first drop comes at ~11 s)")
    p.add_argument("--speed", type=float, default=1.0, help="1 = real time, 0 = as fast as possible")
    p.add_argument("--loop", action="store_true", help="replay again after the end")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--audit", type=Path)
    p.add_argument("--site", type=Path, default=None,
                   help="provisional site (stage, barrier, exits, team bases, clock); default "
                        "ml/demo/site_demo.yaml with --demo (laid out for the synthetic scenario), "
                        "ml/demo/site_live.yaml otherwise (config/site.yaml plus team bases)")
    args = p.parse_args()

    if args.demo:
        root, ep_id = write_demo(Path(tempfile.mkdtemp(prefix="fp-demo-")))
        ds, episode = SynthDataset(root), None
        source = args.source or "labels"
    elif args.live:
        ds, ep_id, source = None, None, args.source or "images"
        episode = Episode.model_validate_json((args.live / "episode.json").read_text(encoding="utf-8"))
    elif args.dataset and args.episode:
        ds, ep_id, source = SynthDataset(args.dataset), args.episode, args.source or "images"
        episode = None
    else:
        p.error("give --demo, --live <folder>, or a dataset and --episode")
    episode = episode or ds.episode(ep_id)
    sensors = [c.sensor_id for c in episode.cameras]
    kinds = {c.sensor_id: c.kind for c in episode.cameras}
    stage = CueStage(args.cues, offset_s=args.music_offset_s) if args.cues and args.cues.exists() else None

    oracle = args.demo and source == "labels"        # synthetic: identities from the simulator

    def detectors():
        if source == "labels":
            return {s: rp.label_detector(identities=oracle) for s in sensors}
        return {s: rp.image_detector(args.weights, args.imgsz or (1280 if kinds[s] == "drone" else 640),
                                     max_det=args.max_det)
                for s in sensors}

    def make_pipeline():
        return rp.Pipeline(episode, detectors(), args.analyzers, args.audit, PostureRule(),
                           fall_source=args.fall_source,
                           # moshpits on the screen from the live analyzers that report them
                           activities=",".join(r for r in args.analyzers.split(",")
                                               if r.split("@")[0] in ("cyclic-motion", "hole-events")),
                           stage=stage, oracle_ids=oracle,
                           tracker=args.tracker,
                           motion_kinds=None if args.motion_kinds == "all"
                           else tuple(k.strip() for k in args.motion_kinds.split(",")))

    def make_steps():
        return (rp.follow(args.live, sensors, source, idle_s=args.idle_s) if args.live
                else rp.replay(ds, ep_id, sensors, source))

    runner = Runner(make_pipeline, make_steps, 0.0 if args.live else args.speed, args.loop and not args.live)
    runner.thread.start()
    print(f"episode {episode.episode_id}, sensors {sensors}, source {source}, speed {args.speed}"
          + (f", cues {stage.track_id} (+{args.music_offset_s:.0f} s)" if stage else ""))
    try:
        site_path = args.site or HERE / ("site_demo.yaml" if args.demo else "site_live.yaml")
        site = DemoSite(site_path, REPO / "config" / "teams.yaml") if site_path else None
        asyncio.run(main_async(runner, args.host, args.port, site, simulation=args.demo))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
