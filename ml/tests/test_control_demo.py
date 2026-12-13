"""Control-screen demo: stage context from cues, operator commands, snapshot, the demo scenario."""

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ml"), str(ROOT / "ml" / "scripts")]

import run_pipeline as rp                                        # noqa: E402
from demo.scenario import CROWD_FALL_T, FIGHT_T, PIT_FALL_T, SURGE_T, write_demo  # noqa: E402
from demo.site import DemoSite                                   # noqa: E402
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
    p = rp.Pipeline(ds.episode(ep), {"c0": rp.label_detector(identities=True)}, rp.DEFAULT_ANALYZERS,
                    echo=lambda s: None, activities="cyclic-motion@1", stage=CueStage(CUES, 20.0),
                    oracle_ids=True)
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


def test_the_demo_raises_the_barrier_push_both_falls_the_fight_and_nothing_else(demo):
    p, _ = demo
    first = {}
    for i in sorted(p.snapshot()["incidents"], key=lambda i: i["t_first"]):
        first.setdefault(i["type"], []).append(i["t_first"])
    assert sorted(first) == ["critical_density", "fallen_person", "fight"]
    assert len(first["fallen_person"]) == 2 and len(first["critical_density"]) == 1
    # one at a time: push (after the drop at ~11 s), fall, fight, fall in the pit
    assert SURGE_T[0] < first["critical_density"][0] < first["fallen_person"][0] - 4
    assert CROWD_FALL_T + 5 <= first["fallen_person"][0] <= CROWD_FALL_T + 8
    assert PIT_FALL_T + 5 <= first["fallen_person"][1] <= PIT_FALL_T + 8
    assert FIGHT_T[0] + 1 <= first["fight"][0] <= FIGHT_T[0] + 6
    density = next(i for i in p.snapshot()["incidents"] if i["type"] == "critical_density")
    assert density["level"] == "attention"                   # never critical: under 5 /m²


def test_the_push_climbs_to_attention_density_at_the_barrier_and_never_to_critical(demo):
    _, timeline = demo
    peak = {round(s["t"]): max((d["d"] for d in s["density"]), default=0) for s in timeline if s["t"] is not None}
    assert max(v for t, v in peak.items() if t < SURGE_T[0]) < 3.6         # ~3 before the drop's push
    assert 4.0 <= max(peak.values()) < 5.0                               # attention, not critical
    assert any(v >= 4.0 for t, v in peak.items() if SURGE_T[1] <= t <= SURGE_T[2])


def test_the_snapshot_has_people_down_and_the_stage(demo):
    p, _ = demo
    s = p.snapshot()
    assert 380 <= len(s["people"]) <= 460 and sum(x["down"] for x in s["people"]) == 2
    assert max(d["d"] for d in s["density"]) < 4                 # the push has eased off by the end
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
    frame = next((ROOT / "contracts" / "dataset-sample").rglob("*.jpg"))
    assert srv.page_response("/frame/c0", lambda s: frame if s == "c0" else None).status_code == 200
    assert srv.page_response("/frame/c9", lambda s: None).status_code == 404

    root, ep = write_demo(tmp_path / "d")
    ds = SynthDataset(root)

    def make():
        return rp.Pipeline(ds.episode(ep), {"c0": rp.label_detector(identities=True)}, rp.DEFAULT_ANALYZERS,
                           echo=lambda s: None, activities="cyclic-motion@1", oracle_ids=True)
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

    site = DemoSite(ROOT / "ml" / "demo" / "site_demo.yaml", ROOT / "config" / "teams.yaml")

    async def main():
        task = asyncio.create_task(srv.main_async(runner, "127.0.0.1", 8798, site, simulation=True))
        await asyncio.sleep(0.3)
        try:
            return await asyncio.wait_for(client(), 5)
        finally:
            task.cancel()

    state, result = asyncio.run(main())
    assert state["type"] == "state" and len(state["incidents"]) == 4     # push, two falls, fight
    assert state["simulation"] and state["clock"].startswith("23:31:") and state["site"]["exits"]
    teams = [i["responder"]["team"] for i in state["incidents"]]
    assert len(set(teams)) == 4                                  # one team per incident (steward on the push)
    assert result["error"] is None and result["request"]["cmd"] == "confirm"


SITE = ROOT / "ml" / "demo" / "site_demo.yaml"
TEAMS = ROOT / "config" / "teams.yaml"


def test_the_nearest_free_team_answers_and_a_crowd_slows_it():
    site = DemoSite(SITE, TEAMS)
    first = site.nearest("fallen_person", (-5.0, 30.0), "main-front")
    assert (first.team_id, first.name) == ("medic-2", "Medic M2")
    assert first.eta_s == pytest.approx(round(5.39 / 1.4))      # straight line, empty ground
    second = site.nearest("fallen_person", (-5.0, 30.0), "main-front", busy={"medic-2"})
    assert second.team_id == "medic-1"                           # mutual aid from another zone
    assert site.nearest("fight", (0.0, 30.0), "main-front").team_id == "security-1"
    assert site.nearest("unknown", (0.0, 0.0), "main-front") is None

    class Grid:                                                  # 3 /m² everywhere: 4x slower
        origin, cell_m, density = (-20.0, 0.0), 2.0, np.full((30, 30), 3.0)
    slow = site.nearest("fallen_person", (-5.0, 30.0), "main-front", Grid())
    assert slow.eta_s == pytest.approx(4 * 5.39 / 1.4, abs=1)


def test_assign_serves_the_oldest_incident_first_one_team_each():
    site = DemoSite(SITE, TEAMS)
    incs = [{"id": "b", "type": "fallen_person", "x": -9.0, "y": 31.0, "t_first": 60.0},
            {"id": "a", "type": "fallen_person", "x": 4.0, "y": 32.0, "t_first": 30.0}]
    got = site.assign(incs, "main-front")
    assert got["a"].team_id == "medic-2" and got["b"].team_id == "medic-1"


def test_clock_and_moshpit_risk_for_the_screen():
    site = DemoSite(SITE, TEAMS)
    assert site.clock(0.0) == "23:30:00" and site.clock(1805.0) == "00:00:05" and site.clock(None) is None
    spec = importlib.util.spec_from_file_location("demo_server2", ROOT / "ml" / "demo" / "server.py")
    srv = importlib.util.module_from_spec(spec)
    sys.modules["demo_server2"] = srv
    spec.loader.exec_module(srv)
    assert srv.festival_clock(65.0) == "23:31:05"
    assert srv.moshpit_risk({"phase": "drop", "readiness": "maximum"}) == "maximum (drop window)"
    assert srv.moshpit_risk({"phase": "breakdown", "readiness": "normal"}) == "normal (no drop near)"
    assert srv.moshpit_risk(None) is None


def test_motion_analyzers_run_only_on_drone_cameras_by_default(tmp_path):
    from festpulse_ml.data.synth_writer import write_dataset
    import math as m
    from demo.scenario import drone_camera
    fighters = {1: lambda t: (0.5 * m.sin(8 * t), 29 + 0.4 * m.cos(10 * t), "upright"),
                2: lambda t: (0.8 + 0.5 * m.sin(8 * t + 1), 29.3 + 0.4 * m.cos(10 * t + 2), "upright")}
    cam = {**drone_camera(), "kind": "fixed"}                                     # same view, fixed kind
    write_dataset(tmp_path, {"f": (fighters, [])}, duration_s=8.0, fps=5.0, camera=cam)
    ds = SynthDataset(tmp_path)

    def run(kinds):
        p = rp.Pipeline(ds.episode("f"), {"c0": rp.label_detector(identities=True)}, rp.DEFAULT_ANALYZERS,
                        echo=lambda s: None, oracle_ids=True, motion_kinds=kinds)
        for step in rp.replay(ds, "f", ["c0"], "labels"):
            p.feed(step)
        return dict(p.candidates)

    assert ("asym-motion@1", "fight") not in run(rp.MOTION_KINDS)
    assert ("asym-motion@1", "fight") in run(None)


def test_the_live_site_takes_its_geometry_from_config_site_yaml_and_sends_the_zones_medic():
    import yaml
    site_yaml = yaml.safe_load((ROOT / "config" / "site.yaml").read_text(encoding="utf-8"))
    live = DemoSite(ROOT / "ml" / "demo" / "site_live.yaml", TEAMS)
    shown = live.static()

    stage = next(o for o in site_yaml["walkable"]["obstacles"] if o["id"] == "stage-main")
    barrier = next(f for f in site_yaml["fences"] if f["id"] == "front-barrier-main")
    assert shown["stage"] == [tuple(p) for p in stage["polygon"]]
    assert shown["barrier"] == [tuple(p) for p in barrier["points"]]
    assert {e["id"] for e in shown["exits"]} == {"gate-main", "gate-faleza"}
    assert {t["id"] for t in shown["teams"]} == {"medic-1", "medic-2", "security-1", "steward-1", "fire-1"}

    # a fall in front of the main stage: medic-2 serves main-front
    r = live.nearest("fallen_person", (230.0, 300.0), "main-front")
    assert r.team_id == "medic-2" and 0 < r.eta_s < 60


def test_live_follow_waits_through_a_pause_unless_idle_s_is_given(tmp_path):
    import shutil
    import threading
    import time as _time
    src = ROOT / "contracts" / "dataset-sample" / "episodes" / "ep-0001"
    labels = (src / "cams" / "c0" / "labels.jsonl").read_text(encoding="utf-8").splitlines()
    out = tmp_path / "live"
    (out / "cams" / "c0").mkdir(parents=True)
    shutil.copy(src / "episode.json", out / "episode.json")
    path = out / "cams" / "c0" / "labels.jsonl"
    path.write_text(labels[0] + "\n", encoding="utf-8")

    def later():
        _time.sleep(0.8)                                         # a pause longer than idle_s below
        with path.open("a", encoding="utf-8") as f:
            f.write(labels[1] + "\n")
    threading.Thread(target=later, daemon=True).start()
    steps = rp.follow(out, ["c0"], "labels", poll_s=0.05, idle_s=None)
    assert [next(steps).line.frame_idx, next(steps).line.frame_idx] == [0, 1]

    started = _time.monotonic()
    assert len(list(rp.follow(out, ["c0"], "labels", poll_s=0.05, idle_s=0.3))) == 2
    assert _time.monotonic() - started < 2.0


def test_the_detector_device_is_cuda_only_when_available():
    from festpulse_ml.perception.bridge import default_device
    torch = pytest.importorskip("torch")
    assert default_device() == ("cuda" if torch.cuda.is_available() else "cpu")


def _server():
    pytest.importorskip("websockets")
    spec = importlib.util.spec_from_file_location("demo_server", ROOT / "ml" / "demo" / "server.py")
    srv = importlib.util.module_from_spec(spec)
    sys.modules["demo_server"] = srv
    spec.loader.exec_module(srv)
    return srv


def test_the_server_serves_the_classic_screen_and_crops_zoomed_on_the_person():
    srv = _server()
    from PIL import Image
    assert srv.page_response("/classic").status_code == 200
    assert b"FestPulse" in srv.page_response("/classic").body
    frame = sorted((ROOT / "contracts" / "dataset-sample").rglob("*.jpg"))[0]
    crop = {"sensor": "c1", "image": str(frame), "frame_id": 0, "t": 1.0, "box": [577, 360, 584, 369]}
    r = srv.page_response("/crop/inc-1", crop=lambda i: crop if i == "inc-1" else None)
    assert r.status_code == 200 and r.headers["Content-Type"] == "image/jpeg"
    from io import BytesIO
    img = Image.open(BytesIO(r.body)).convert("RGB")
    assert img.size == (256, 256)
    red = sum(1 for p in np.asarray(img).reshape(-1, 3) if p[0] > 200 and p[1] < 90 and p[2] < 90)
    assert red > 1000                                              # the thick box is drawn
    assert srv.page_response("/crop/inc-9", crop=lambda i: None).status_code == 404


def test_drones_have_screen_names_from_config_sensors_yaml():
    names = _server().sensor_names()
    assert names["drone-t1-rgb"] == "Drone T1" and names["cam-foh-1"] == "cam-foh-1"


def test_the_live_site_says_where_an_incident_is_in_words_and_sends_zone_outlines():
    site = DemoSite(ROOT / "ml" / "demo" / "site_live.yaml", ROOT / "config" / "teams.yaml")
    assert {z["id"] for z in site.zones} == {"main-golden", "main-front"}
    assert {z["id"] for z in site.static()["zones"]} == {"main-golden", "main-front"}
    x, y = next(m["point"] for m in site.landmarks if m["id"] == "foh-main")   # facing 198
    ahead = site.place(x - 12 * np.sin(np.radians(18)), y - 12 * np.cos(np.radians(18)), "main-front")
    assert ahead == "main-front · 12 m in front of Main stage sound tower"
    assert site.place(5000, 5000, "main-front") == "main-front"


def test_the_snapshot_gives_fps_and_latency_per_camera_and_a_crop_slot_per_incident(demo):
    p, _ = demo
    snap = p.snapshot()
    cam = snap["cameras"][0]
    assert 4 <= cam["fps"] <= 30 and cam["latency_ms"] >= 0 and cam["modality"]
    assert snap["incidents"] and all("crop" in i for i in snap["incidents"])


def test_the_crop_at_detection_is_the_person_down_nearest_the_incident(demo):
    p, _ = demo
    inc = next(i for i in p.incidents.values() if i.type.value == "fallen_person") \
        if hasattr(next(iter(p.incidents.values())).type, "value") \
        else next(i for i in p.incidents.values() if i.type == "fallen_person")
    s, obs = next(iter(p.latest.items()))
    p.last_with_image = {s: (Path("frame.jpg"), obs)}
    crop = p._crop_at_detection(inc, p.now)
    assert crop and crop["sensor"] == s and crop["image"] == "frame.jpg"
    down = [t for t in obs.tracks if t.box.cls == "person_down"]
    assert [round(down[0].box.x1)] == crop["box"][:1] or any(round(t.box.x1) == crop["box"][0] for t in down)


@pytest.mark.skipif(not rp.DEFAULT_WEIGHTS.exists(), reason="fp-person-det weights not fetched")
def test_the_detection_cache_gives_the_detector_boxes_without_loading_it(tmp_path, monkeypatch):
    ds = SynthDataset(ROOT / "contracts" / "dataset-sample")
    ep_dir = ds.root / "episodes" / "ep-0001"
    steps = [s for s in rp.replay(ds, "ep-0001", ["c0"], "images")][:3]
    first = rp.image_detector(rp.DEFAULT_WEIGHTS, 640, tmp_path, ep_dir, "c0")
    boxes = [first(s) for s in steps]

    import festpulse_ml.perception.bridge as bridge

    def no_model(*a, **k):
        raise AssertionError("the model was loaded although every frame is cached")
    monkeypatch.setattr(bridge, "UltralyticsDetector", no_model)
    again = rp.image_detector(rp.DEFAULT_WEIGHTS, 640, tmp_path, ep_dir, "c0")
    for s, b in zip(steps, boxes):
        assert [(round(x.x1, 2), x.cls) for x in again(s)] == [(round(x.x1, 2), x.cls) for x in b]
    path = rp.detection_cache_path(tmp_path, ep_dir, "c0", 640, rp.DEFAULT_WEIGHTS)
    assert path.parent.name.startswith("ep-0001-") and path.name.startswith("c0-640-")


def _load_server():
    spec = importlib.util.spec_from_file_location("demo_server", ROOT / "ml" / "demo" / "server.py")
    srv = importlib.util.module_from_spec(spec)
    sys.modules["demo_server"] = srv
    spec.loader.exec_module(srv)
    return srv


def test_a_field_team_takes_its_incident_from_dispatch_to_resolved(tmp_path):
    pytest.importorskip("websockets")
    srv = _load_server()
    root, ep = write_demo(tmp_path)
    ds = SynthDataset(root)
    p = rp.Pipeline(ds.episode(ep), {"c0": rp.label_detector(identities=True)}, rp.DEFAULT_ANALYZERS,
                    echo=lambda s: None, activities="cyclic-motion@1", oracle_ids=True)
    for step in rp.replay(ds, ep, ["c0"], "labels"):
        p.feed(step)
    p.finish()
    site = DemoSite(SITE, TEAMS)
    fall = min((i for i, inc in p.incidents.items() if rp._v(inc.type) == "fallen_person"),
               key=lambda i: int(i.split("-")[1]))

    assert p.command("confirm", fall) is None
    assert srv.dispatch_proposed(p, site, fall, "op-1") is None          # the card's proposal
    inc = next(i for i in p.snapshot()["incidents"] if i["id"] == fall)
    team = inc["teams"][0]
    assert inc["state"] == "dispatched" and team.startswith("medic-")
    other = "medic-1" if team == "medic-2" else "medic-2"
    medic = {"role": "medic", "team_id": team}

    assert p.command("ack", fall, actor={"role": "medic", "team_id": other}).startswith("forbidden")
    assert p.command("on_scene", fall, actor=medic).startswith("invalid_state")
    for cmd in ("ack", "en_route", "on_scene", "resolve"):
        assert p.command(cmd, fall, actor=medic) is None
    inc = next(i for i in p.snapshot()["incidents"] if i["id"] == fall)
    assert [e["state"] for e in inc["timeline"]] == ["detected", "confirmed", "dispatched", "acknowledged",
                                                      "en_route", "on_scene", "resolved"]
    assert [e["role"] for e in inc["timeline"][3:]] == ["medic"] * 4
    ts = [e["t"] for e in inc["timeline"]]
    assert ts == sorted(ts)


def test_field_commands_need_a_field_role_and_team():
    srv = _load_server()
    assert srv.field_actor({"cmd": "confirm", "incident_id": "inc-1"}) is None       # the control screen
    assert srv.field_actor({"cmd": "ack", "actor": {"role": "medic", "team_id": "medic-1"}}) == \
        {"role": "medic", "team_id": "medic-1"}
    for bad in ({"cmd": "confirm", "actor": {"role": "medic", "team_id": "medic-1"}},
                {"cmd": "ack", "actor": {"role": "control", "team_id": "medic-1"}},
                {"cmd": "ack", "actor": {"role": "medic"}}):
        with pytest.raises(ValueError):
            srv.field_actor(bad)
    assert srv.page_response("/field").status_code in (200, 404)    # 404 only without apps/field-web


def test_places_come_from_the_site_plan_when_the_site_file_lists_no_landmarks():
    demo = DemoSite(SITE, TEAMS)
    assert demo.place(4.5, 32.0, "main-front") == "main-front · 13 m right of Sound tower"
    festival = DemoSite(ROOT / "sim" / "demo" / "site_festival.yaml", TEAMS)
    assert "Main stage sound tower" in festival.place(228.7 + 10, 306.1, "main-golden")
