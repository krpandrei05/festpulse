"""Control-screen demo: stage context from cues, operator commands, snapshot, the demo scenario."""

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ml"), str(ROOT / "ml" / "scripts")]

import run_pipeline as rp                                        # noqa: E402
from demo.scenario import CROWD_FALL_T, FIGHT_T, PIT_FALL_T, write_demo  # noqa: E402
from demo.stage import CueStage                                  # noqa: E402

from festpulse_ml.data.synth import SynthDataset                 # noqa: E402

CUES = ROOT / "config" / "cues" / "techno-festival.json"        # hand drops 31.31, 82.57, 141.44, 184.0


def test_stage_counts_down_to_the_next_drop_and_up_after_it():
    st = CueStage(CUES, offset_s=0.0)
    before, during, later = st(20.0), st(40.0), st(70.0)
    assert (before.phase, before.time_to_drop_s, before.readiness) == ("build_up", 11.3, "elevated")
    assert (during.phase, during.since_drop_s, during.readiness) == ("drop", 8.7, "maximum")
    assert later.phase == "build_up" and later.time_to_drop_s == pytest.approx(12.6)
    assert 0.0 <= during.energy <= 1.0 and during.bpm == pytest.approx(131.3)


def test_stage_offset_and_looping():
    st = CueStage(CUES, offset_s=20.0)
    assert st(11.3).time_to_drop_s == pytest.approx(0.0, abs=0.1)
    assert st.position(st.duration_s) == pytest.approx(20.0)


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    root, ep = write_demo(tmp_path_factory.mktemp("demo"))
    ds = SynthDataset(root)
    p = rp.Pipeline(ds.episode(ep), {"c0": rp.label_detector()}, rp.DEFAULT_ANALYZERS,
                    echo=lambda s: None, activities="cyclic-motion@1", stage=CueStage(CUES, 20.0))
    timeline = []
    for step in rp.replay(ds, ep, ["c0"], "labels"):
        p.feed(step)
        if step.line.frame_idx % 10 == 0:
            timeline.append(p.snapshot())
    p.finish()
    return p, timeline


def test_the_demo_shows_a_normal_pit_that_turns_into_an_incident_after_someone_goes_down(demo):
    _, timeline = demo
    states = {round(s["t"]): [m["state"] for m in s["moshpits"]] for s in timeline if s["t"] is not None}
    assert all(v == ["normal"] for t, v in states.items() if 10 <= t < PIT_FALL_T)
    assert all(v == ["incident"] for t, v in states.items() if PIT_FALL_T + 5 <= t)


def test_the_demo_raises_both_falls_the_fight_and_nothing_else(demo):
    p, _ = demo
    first = {}
    for i in sorted(p.snapshot()["incidents"], key=lambda i: i["t_first"]):
        first.setdefault(i["type"], []).append(i["t_first"])
    assert sorted(first) == ["fallen_person", "fight"] and len(first["fallen_person"]) == 2
    assert CROWD_FALL_T + 5 <= first["fallen_person"][0] <= CROWD_FALL_T + 8
    assert PIT_FALL_T + 5 <= first["fallen_person"][1] <= PIT_FALL_T + 8
    assert FIGHT_T[0] + 1 <= first["fight"][0] <= FIGHT_T[0] + 6
    assert not any(t == "critical_density" for (_, t) in p.candidates)      # a sparse crowd


def test_the_snapshot_has_people_down_and_the_stage(demo):
    p, _ = demo
    s = p.snapshot()
    assert len(s["people"]) == 36 and sum(x["down"] for x in s["people"]) == 2
    assert s["stage"]["bpm"] == pytest.approx(131.3)
    json.dumps(s)                                                # plain JSON for the websocket


def test_operator_commands_go_through_central_and_bad_ones_are_rejected(demo):
    p, _ = demo
    a, b = sorted((i for i, inc in p.incidents.items() if rp._v(inc.type) == "fallen_person"),
                  key=lambda i: int(i.split("-")[1]))
    assert p.command("resolve", a) == "invalid_state: incident is not confirmed"
    assert p.command("confirm", a) is None
    assert p.command("resolve", a) is None
    assert p.command("dismiss", b) is None
    assert p.command("confirm", "inc-nope").startswith("unknown_incident")
    states = {i["id"]: i["state"] for i in p.snapshot()["incidents"]}
    assert (states[a], states[b]) == ("resolved", "dismissed")


def test_the_server_serves_the_page_and_relays_commands(tmp_path):
    pytest.importorskip("websockets")
    spec = importlib.util.spec_from_file_location("demo_server", ROOT / "ml" / "demo" / "server.py")
    srv = importlib.util.module_from_spec(spec)
    sys.modules["demo_server"] = srv
    spec.loader.exec_module(srv)
    assert srv.page_response("/").status_code == 200 and srv.page_response("/ws") is None
    assert srv.page_response("/etc/passwd").status_code == 404

    root, ep = write_demo(tmp_path / "d")
    ds = SynthDataset(root)

    def make():
        return rp.Pipeline(ds.episode(ep), {"c0": rp.label_detector()}, rp.DEFAULT_ANALYZERS,
                           echo=lambda s: None, activities="cyclic-motion@1")
    runner = srv.Runner(make, lambda: rp.replay(ds, ep, ["c0"], "labels"), speed=0, loop=False)
    runner.thread.start()
    runner.thread.join()

    from websockets.asyncio.client import connect

    async def client():
        async with connect("ws://127.0.0.1:8798/ws") as ws:
            state = json.loads(await ws.recv())
            await ws.send(json.dumps({"cmd": "confirm", "incident_id": state["incidents"][0]["id"]}))
            while (m := json.loads(await ws.recv()))["type"] != "result":
                pass
            return state, m

    async def main():
        task = asyncio.create_task(srv.main_async(runner, "127.0.0.1", 8798))
        await asyncio.sleep(0.3)
        try:
            return await asyncio.wait_for(client(), 5)
        finally:
            task.cancel()

    state, result = asyncio.run(main())
    assert state["type"] == "state" and len(state["incidents"]) == 3
    assert result["error"] is None and result["request"]["cmd"] == "confirm"
