"""The in-process runner: episode -> perception bridge -> rule twins -> central (fp_central)."""

import importlib.util
import json
import math
import shutil
import sys
import threading
import time
from pathlib import Path

import pytest

from festpulse_ml.data.synth import SynthDataset
from synth_writer import write_dataset

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "contracts" / "dataset-sample"
WEIGHTS = ROOT / "ml" / "models" / "fp-person-det" / "0.1.0" / "weights.pt"

spec = importlib.util.spec_from_file_location("run_pipeline", ROOT / "ml" / "scripts" / "run_pipeline.py")
rp = importlib.util.module_from_spec(spec)
sys.modules["run_pipeline"] = rp          # dataclasses look their module up
spec.loader.exec_module(rp)

_sample = SynthDataset(SAMPLE)
_line0 = _sample.labels("ep-0001", "c0")[0]
_cam = {c.sensor_id: c for c in _sample.episode("ep-0001").cameras}["c0"]
FIXED = {"kind": "fixed", "intrinsics": _cam.intrinsics.model_dump(), "height_m": _cam.height_m,
         "position": list(_line0.pose.position), "rotation": list(_line0.pose.rotation)}
CROWD_AT = [p.ground for p in _line0.people[:8]]           # spots the sample camera sees well


def crowd():
    return {100 + i: (lambda x, y: lambda t: (x, y, "upright"))(*xy) for i, xy in enumerate(CROWD_AT[1:])}


def falls(x, y, at, yaw):
    return lambda t: (x, y, "down", yaw) if t >= at else (x, y, "upright", 0.0)


def across_view(x, y):
    """yaw of a body lying across the fixed camera's line of sight"""
    return math.atan2(y - FIXED["position"][1], x - FIXED["position"][0]) + math.pi / 2


@pytest.fixture
def ds(tmp_path):
    x, y = CROWD_AT[0]
    return SynthDataset(write_dataset(tmp_path / "d", {
        "fall": ({1: falls(x, y, 4.0, across_view(x, y)), **crowd()},
                 [{"type": "fallen_person", "t_start": 4.0, "t_end": 20.0, "person_ids": [1]}]),
        "calm": (crowd(), []),
    }, camera=FIXED))


def run(ds, ep, lines=None):
    episode = ds.episode(ep)
    p = rp.Pipeline(episode, {"c0": rp.label_detector()}, rp.DEFAULT_ANALYZERS, echo=lines.append if
                    lines is not None else (lambda s: None))
    return rp.run(rp.replay(ds, ep, ["c0"], "labels"), p)


def test_a_fall_becomes_one_fallen_person_incident_in_central(ds):
    lines = []
    p = run(ds, "fall", lines)

    [inc] = p.incidents.values()
    assert (rp._v(inc.type), inc.level, inc.state, inc.raised_by) == (
        "fallen_person", "critical", "detected", "persistence")
    assert math.dist(inc.location.ground, CROWD_AT[0]) < 1.0
    first = next(l for l in lines if "NEW" in l)
    t_raised = float(first.split("t=")[1].split("s]")[0])
    assert 9.0 <= t_raised <= 11.5                # 5 s down + 1 s central persistence (+ 2 Hz)
    assert [a for a in p.alerts if a.role == "control"]


def test_a_calm_crowd_raises_nothing(ds):
    p = run(ds, "calm")
    assert p.incidents == {} and sum(p.candidates.values()) == 0


def test_the_audit_log_is_written_and_verifies(ds, tmp_path):
    from fp_central.audit import verify
    episode = ds.episode("fall")
    p = rp.Pipeline(episode, {"c0": rp.label_detector()}, rp.DEFAULT_ANALYZERS,
                    audit=tmp_path / "audit.jsonl", echo=lambda s: None)
    rp.run(rp.replay(ds, "fall", ["c0"], "labels"), p)
    assert verify(tmp_path / "audit.jsonl")


def test_live_mode_follows_lines_as_they_are_appended(ds, tmp_path):
    src = Path(ds.root) / "episodes" / "fall"
    dst = tmp_path / "live"
    (dst / "cams" / "c0").mkdir(parents=True)
    shutil.copy(src / "episode.json", dst / "episode.json")
    lines = (src / "cams" / "c0" / "labels.jsonl").read_text().splitlines(keepends=True)

    def writer():
        with (dst / "cams" / "c0" / "labels.jsonl").open("w") as f:
            for i in range(0, len(lines), 20):          # 2 s of labels at a time, half-line split
                chunk = "".join(lines[i:i + 20])
                f.write(chunk[:-5]); f.flush(); time.sleep(0.01)
                f.write(chunk[-5:]); f.flush(); time.sleep(0.01)

    th = threading.Thread(target=writer)
    th.start()
    from fp_contracts.dataset import Episode
    episode = Episode.model_validate_json((dst / "episode.json").read_text())
    p = rp.Pipeline(episode, {"c0": rp.label_detector()}, rp.DEFAULT_ANALYZERS, echo=lambda s: None)
    rp.run(rp.follow(dst, ["c0"], "labels", poll_s=0.01, idle_s=0.5), p)
    th.join()

    assert [rp._v(i.type) for i in p.incidents.values()] == ["fallen_person"]


@pytest.mark.skipif(not WEIGHTS.exists(), reason="fp-person-det weights not fetched")
def test_the_sample_images_run_end_to_end_with_the_detector_and_raise_nothing():
    episode = _sample.episode("ep-0001")
    dets = {"c0": rp.image_detector(WEIGHTS, 640), "c1": rp.image_detector(WEIGHTS, 1280)}
    p = rp.run(rp.replay(_sample, "ep-0001", ["c0", "c1"], "images"),
               rp.Pipeline(episode, dets, rp.DEFAULT_ANALYZERS, echo=lambda s: None))
    assert len(p.perception_ms) == 40 and p.incidents == {}
