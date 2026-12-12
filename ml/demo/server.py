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
from demo.stage import CueStage                                    # noqa: E402
from fp_contracts.dataset import Episode                           # noqa: E402

from festpulse_ml.data.synth import SynthDataset                   # noqa: E402
from festpulse_ml.perception.posture import PostureRule            # noqa: E402

COMMANDS = ("confirm", "dismiss", "resolve")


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


def page_response(path: str) -> Response | None:
    if path.split("?")[0] == "/ws":
        return None                                                # websocket handshake
    if path.split("?")[0] in ("/", "/index.html"):
        body = (HERE / "index.html").read_bytes()
        return Response(200, "OK", Headers({"Content-Type": "text/html; charset=utf-8",
                                            "Content-Length": str(len(body)),
                                            "Cache-Control": "no-store"}), body)
    return Response(404, "Not Found", Headers({"Content-Length": "0"}), b"")


async def main_async(runner: Runner, host: str, port: int) -> None:
    clients = set()

    async def handler(ws):
        clients.add(ws)
        try:
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                    if msg.get("cmd") not in COMMANDS:
                        raise ValueError(f"unknown command {msg.get('cmd')!r}")
                    err = runner.pipeline.command(msg["cmd"], str(msg["incident_id"]),
                                                  user=str(msg.get("user", "operator")))
                except (ValueError, KeyError, json.JSONDecodeError) as e:
                    err = str(e)
                await ws.send(json.dumps({"type": "result", "request": msg if isinstance(msg, dict) else None,
                                          "error": err}))
        finally:
            clients.discard(ws)

    async def push():
        while True:
            if clients:
                broadcast(clients, json.dumps({"type": "state", **runner.pipeline.snapshot()}))
            await asyncio.sleep(0.2)

    async with serve(handler, host, port,
                     process_request=lambda conn, req: page_response(req.path)):
        print(f"control screen: http://{'localhost' if host in ('0.0.0.0', '127.0.0.1') else host}:{port}/")
        await push()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dataset", nargs="?")
    p.add_argument("--episode")
    p.add_argument("--demo", action="store_true", help="synthetic pit episode (labels, no Unity)")
    p.add_argument("--live", type=Path)
    p.add_argument("--source", choices=("images", "labels"), default=None,
                   help="default: labels for --demo, images otherwise")
    p.add_argument("--analyzers", default=rp.DEFAULT_ANALYZERS)
    p.add_argument("--weights", type=Path, default=rp.DEFAULT_WEIGHTS)
    p.add_argument("--cues", type=Path, default=REPO / "config" / "cues" / "techno-festival.json")
    p.add_argument("--music-offset-s", type=float, default=20.0,
                   help="track position at episode t = 0 (20 s: the first drop comes at ~11 s)")
    p.add_argument("--speed", type=float, default=1.0, help="1 = real time, 0 = as fast as possible")
    p.add_argument("--loop", action="store_true", help="replay again after the end")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--audit", type=Path)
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
    else:
        p.error("give --demo, --live <folder>, or a dataset and --episode")
    episode = episode or ds.episode(ep_id)
    sensors = [c.sensor_id for c in episode.cameras]
    kinds = {c.sensor_id: c.kind for c in episode.cameras}
    stage = CueStage(args.cues, offset_s=args.music_offset_s) if args.cues and args.cues.exists() else None

    def detectors():
        if source == "labels":
            return {s: rp.label_detector() for s in sensors}
        return {s: rp.image_detector(args.weights, 1280 if kinds[s] == "drone" else 640) for s in sensors}

    def make_pipeline():
        return rp.Pipeline(episode, detectors(), args.analyzers, args.audit, PostureRule(),
                           activities="cyclic-motion@1", stage=stage)

    def make_steps():
        return (rp.follow(args.live, sensors, source) if args.live
                else rp.replay(ds, ep_id, sensors, source))

    runner = Runner(make_pipeline, make_steps, 0.0 if args.live else args.speed, args.loop and not args.live)
    runner.thread.start()
    print(f"episode {episode.episode_id}, sensors {sensors}, source {source}, speed {args.speed}"
          + (f", cues {stage.track_id} (+{args.music_offset_s:.0f} s)" if stage else ""))
    try:
        asyncio.run(main_async(runner, args.host, args.port))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
