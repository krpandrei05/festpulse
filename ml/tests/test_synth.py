"""Loaders and converters for the simulator's training data (architecture §11), on the
committed sample in contracts/dataset-sample/ (1 clip episode, cameras c0 and c1, 40 label
frames at 10 fps, an image every 2nd frame, 30 upright people)."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.data.synth_windows import WindowNoise, label_windows
from festpulse_ml.data.synth_yolo import CLASSES, build_yolo

SAMPLE = Path(__file__).resolve().parents[2] / "contracts" / "dataset-sample"


@pytest.fixture
def sample_copy(tmp_path):
    dst = tmp_path / "sample"
    shutil.copytree(SAMPLE, dst)
    return dst


def edit_labels(root: Path, cam: str, edit) -> None:
    path = root / "episodes" / "ep-0001" / "cams" / cam / "labels.jsonl"
    lines = [edit(json.loads(line)) for line in path.read_text().splitlines()]
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))


# --- loading -------------------------------------------------------------------------------

def test_the_sample_loads_with_its_episodes_cameras_and_labels():
    ds = SynthDataset(SAMPLE)

    assert ds.manifest.dataset == "fp-synth-sample"
    assert ds.episode_ids() == ["ep-0001"] and ds.episode_ids("train") == ["ep-0001"]
    assert ds.episode_ids("test") == []
    ep = ds.episode("ep-0001")
    assert [c.sensor_id for c in ep.cameras] == ["c0", "c1"]
    labels = ds.labels("ep-0001", "c1")
    assert len(labels) == 40 and labels[3].t == pytest.approx(0.3)
    assert len(labels[0].people) == 30


def test_image_frames_are_the_labelled_frames_that_have_an_image():
    ds = SynthDataset(SAMPLE)

    frames = list(ds.image_frames())

    assert len(frames) == 40                                   # 20 per camera
    ep, cam, line, image = frames[0]
    assert line.has_image and image.exists()
    assert image.name == f"{line.frame_idx:06d}.jpg"


# --- YOLO ----------------------------------------------------------------------------------

def test_yolo_export_writes_one_label_file_per_image_and_a_two_class_yaml(tmp_path):
    out = build_yolo(SynthDataset(SAMPLE), tmp_path / "yolo", splits=["train"])

    images = sorted((tmp_path / "yolo" / "images" / "train").glob("*.jpg"))
    labels = sorted((tmp_path / "yolo" / "labels" / "train").glob("*.txt"))
    assert len(images) == len(labels) == 40
    assert images[0].stem == labels[0].stem == "ep-0001_c0_000000"
    assert out["train"] == {"images": 40, "boxes": 40 * 30, "person_down": 0}
    yaml = (tmp_path / "yolo" / "data.yaml").read_text()
    assert "0: person" in yaml and "1: person_down" in yaml
    assert "val: images/train" in yaml                          # the sample has no val split
    assert CLASSES == ("person", "person_down")


def test_yolo_lines_are_normalised_boxes_of_the_labelled_people(tmp_path):
    ds = SynthDataset(SAMPLE)
    build_yolo(ds, tmp_path / "yolo", splits=["train"])
    first = ds.labels("ep-0001", "c1")[0].people[0]

    rows = (tmp_path / "yolo" / "labels" / "train" / "ep-0001_c1_000000.txt").read_text().splitlines()
    cls, cx, cy, w, h = rows[0].split()

    x1, y1, x2, y2 = first.bbox
    assert cls == "0"
    assert float(cx) == pytest.approx((x1 + x2) / 2 / 1280, abs=1e-5)
    assert float(h) == pytest.approx((y2 - y1) / 720, abs=1e-5)


def test_posture_down_becomes_person_down_and_sitting_stays_person(sample_copy, tmp_path):
    def mark(line):
        line["people"][0]["posture"] = "down"
        line["people"][1]["posture"] = "sitting"
        return line
    edit_labels(sample_copy, "c0", mark)

    out = build_yolo(SynthDataset(sample_copy), tmp_path / "yolo", splits=["train"])

    assert out["train"]["person_down"] == 20
    rows = (tmp_path / "yolo" / "labels" / "train" / "ep-0001_c0_000000.txt").read_text().splitlines()
    assert [r.split()[0] for r in rows[:3]] == ["1", "0", "0"]


def test_barely_visible_people_can_be_left_out(sample_copy, tmp_path):
    def hide(line):
        line["people"][0]["visible_frac"] = 0.1
        return line
    edit_labels(sample_copy, "c0", hide)

    out = build_yolo(SynthDataset(sample_copy), tmp_path / "yolo", splits=["train"], min_visible=0.2)

    assert out["train"]["boxes"] == 40 * 30 - 20


# --- SensorWindows for rule twins and temporal models ---------------------------------------

def test_windows_are_resampled_to_5_fps_and_timed_by_ts():
    ds = SynthDataset(SAMPLE)

    wins = label_windows(ds, "ep-0001", "c1", window_s=2.0, step_s=1.0, fps=5.0, drop=0.0,
                         noise=WindowNoise.none(), seed=0)

    assert len(wins) == 2                                       # ends at 2.0 s and 3.0 s
    w = wins[0]
    assert (w.sensor_id, w.zone_id, w.modality, w.camera_height_m) == ("c1", "main-front", "rgb", 65.0)
    ts = np.array([f.ts for f in w.frames])
    assert np.allclose(np.diff(ts), 0.2, atol=1e-6)
    assert ts[-1] - ts[0] <= 2.0
    assert len(w.frames[0].tracks) == 30


def test_windows_follow_label_time_not_frame_counts(sample_copy):
    def slow(line):                                             # same frames, labelled at 5 fps
        line["t"] = round(line["frame_idx"] * 0.2, 3)
        return line
    edit_labels(sample_copy, "c1", slow)

    wins = label_windows(SynthDataset(sample_copy), "ep-0001", "c1", window_s=2.0, step_s=1.0,
                         fps=5.0, drop=0.0, noise=WindowNoise.none(), seed=0)

    assert len(wins) == 6                                       # 7.8 s of labels now
    assert [f.frame_id for f in wins[0].frames][:3] == [1, 2, 3]       # (0, 2] s at 5 fps


def test_noise_free_windows_carry_the_true_ground_and_track_ids():
    ds = SynthDataset(SAMPLE)
    w = label_windows(ds, "ep-0001", "c1", window_s=1.0, step_s=1.0, fps=5.0, drop=0.0,
                      noise=WindowNoise.none(), seed=0)[0]
    first = {o.track_id: o for o in w.frames[0].tracks}
    line = next(x for x in ds.labels("ep-0001", "c1") if x.frame_idx == w.frames[0].frame_id)
    truth = {p.pid: p.ground for p in line.people}

    assert set(first) == set(truth)
    for pid, o in first.items():
        assert o.ground == pytest.approx(tuple(truth[pid]))
        assert o.box.cls == "person" and o.keypoints is None


def test_edge_like_noise_moves_points_drops_frames_and_misses_people():
    ds = SynthDataset(SAMPLE)
    clean = label_windows(ds, "ep-0001", "c1", 3.0, 1.0, 5.0, 0.0, WindowNoise.none(), seed=0)[0]

    noisy = label_windows(ds, "ep-0001", "c1", 3.0, 1.0, 5.0, drop=0.3,
                          noise=WindowNoise(ground_bias_m=0.0, ground_jitter_m=0.5, miss=0.2), seed=1)[0]

    assert len(noisy.frames) < len(clean.frames)
    assert noisy.frames[-1].ts == clean.frames[-1].ts          # the newest frame is kept
    n_clean = sum(len(f.tracks) for f in clean.frames if f.frame_id in {g.frame_id for g in noisy.frames})
    assert sum(len(f.tracks) for f in noisy.frames) < n_clean
    shifts = [np.hypot(o.ground[0] - c.ground[0], o.ground[1] - c.ground[1])
              for f in noisy.frames for o in f.tracks
              for g in clean.frames if g.frame_id == f.frame_id
              for c in g.tracks if c.track_id == o.track_id]
    assert 0.2 < np.mean(shifts) < 1.0


def test_same_seed_same_windows():
    ds = SynthDataset(SAMPLE)
    args = ("ep-0001", "c1", 2.0, 1.0, 5.0, 0.3, WindowNoise(), 7)
    a, b = label_windows(ds, *args), label_windows(ds, *args)
    assert [[(o.track_id, o.ground) for o in f.tracks] for f in a[0].frames] == \
           [[(o.track_id, o.ground) for o in f.tracks] for f in b[0].frames]


def test_keypoints_are_passed_on_only_when_asked():
    ds = SynthDataset(SAMPLE)

    w = label_windows(ds, "ep-0001", "c0", 1.0, 1.0, 5.0, 0.0, WindowNoise.none(), seed=0,
                      keypoints=True)[0]

    kp = w.frames[0].tracks[0].keypoints
    assert kp.shape == (17, 3)
    assert {round(float(c), 2) for c in kp[:, 2]} <= {0.0, 0.3, 0.9}           # vis 0/1/2 -> confidence


@pytest.mark.parametrize("seed", range(10))
def test_rule_twins_raise_nothing_on_a_calm_crowd_at_default_noise(seed):
    """The sample is a dancing crowd. At 0.15 m of per-frame jitter or more, asym-motion
    starts to see fights in it (measured on this sample): S5 calibrates, S11 measures the
    real jitter on edge recordings."""
    from festpulse_ml.registry import load_many
    ds = SynthDataset(SAMPLE)
    for cam in ("c0", "c1"):
        w = label_windows(ds, "ep-0001", cam, 3.0, 1.0, 5.0, 0.2, WindowNoise(), seed=seed)[0]
        for analyzer in load_many("lying-persistence@1,asym-motion@1,cyclic-motion@1"):
            out = analyzer.analyze(w, None)
            assert out.candidates == [] and all(a.state == "normal" for a in out.activities)
