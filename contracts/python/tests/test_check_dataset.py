"""check_dataset finds format problems in a dataset (docs/architecture.md section 11)."""

import copy
import json
from pathlib import Path

from PIL import Image

from fp_contracts.check_dataset import check_dataset

W, H = 64, 48  # tiny frames keep the fixtures fast

MANIFEST = {
    "label_schema": 1, "dataset": "fp-synth-test", "created": "2026-12-12T12:00:00Z",
    "sim_git_sha": "abc123", "generator_config": {"seed": 1},
    "classes": ["person", "person_down"], "keypoint_format": "coco17",
    "splits": {"train": ["ep-0001"], "val": [], "test": []},
    "test_holdout": {"zones": [], "time_of_day": [], "camera_height_m": []},
}

EPISODE = {
    "episode_id": "ep-0001", "kind": "clip", "seed": 7, "zone": "main-front",
    "duration_s": 0.2, "fps": 10, "image_every": 2,
    "conditions": {"time_of_day": "day", "stage_lights": False, "lasers": False, "strobe": False,
                   "smoke": 0.0, "density_target": 0.5, "clothing_variant": "summer"},
    "cameras": [{"sensor_id": "c0", "kind": "fixed", "modality": "rgb", "width": W, "height": H,
                 "intrinsics": {"fx": 50.0, "fy": 50.0, "cx": 32.0, "cy": 24.0}, "height_m": 10.0,
                 "static_pose": {"position": [0.0, -20.0, 10.0], "rotation": [0.0, 0.0, 0.0, 1.0]}}],
    "events": [],
    "stage": {"stage_id": "main", "drop_times_s": []},
}

KP_INSIDE = [[30.0, 20.0, 2]] * 17


def person(pid: int = 1, ground=(0.0, 0.0), bbox=(20.0, 10.0, 40.0, 40.0), kp=KP_INSIDE) -> dict:
    return {"pid": pid, "bbox": list(bbox), "bbox_source": "bounds", "visible_frac": 1.0,
            "ground": list(ground), "head": [30.0, 12.0], "posture": "upright",
            "activity": "walking", "kp": [list(k) for k in kp]}


def label_lines() -> list[dict]:
    pose = {"position": [0.0, -20.0, 10.0], "rotation": [0.0, 0.0, 0.0, 1.0]}
    return [
        {"frame_idx": 0, "t": 0.0, "has_image": True, "pose": pose, "people": [person(ground=(0.0, 0.0))]},
        {"frame_idx": 1, "t": 0.1, "has_image": False, "pose": pose, "people": [person(ground=(0.14, 0.0))]},
    ]


def write_dataset(root: Path, manifest=None, episode=None, lines=None, images=(0,), size=(W, H)) -> Path:
    manifest = copy.deepcopy(MANIFEST) if manifest is None else manifest
    episode = copy.deepcopy(EPISODE) if episode is None else episode
    lines = label_lines() if lines is None else lines
    (root / "manifest.json").parent.mkdir(parents=True, exist_ok=True)
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    ep_dir = root / "episodes" / episode["episode_id"]
    cam_dir = ep_dir / "cams" / "c0"
    (cam_dir / "frames").mkdir(parents=True)
    (ep_dir / "episode.json").write_text(json.dumps(episode), encoding="utf-8")
    (cam_dir / "labels.jsonl").write_text("".join(json.dumps(l) + "\n" for l in lines), encoding="utf-8")
    for idx in images:
        Image.new("RGB", size, (90, 120, 160)).save(cam_dir / "frames" / f"{idx:06d}.jpg", quality=90)
    return root


def test_a_valid_dataset_has_no_problems(tmp_path: Path) -> None:
    assert check_dataset(write_dataset(tmp_path)) == []


def test_a_frame_marked_has_image_without_its_jpeg_is_reported(tmp_path: Path) -> None:
    problems = check_dataset(write_dataset(tmp_path, images=()))
    assert problems == ["episodes/ep-0001/cams/c0/frames/000000.jpg: missing (has_image is true)"]


def test_a_jpeg_for_a_frame_without_has_image_is_reported(tmp_path: Path) -> None:
    problems = check_dataset(write_dataset(tmp_path, images=(0, 1)))
    assert problems == ["episodes/ep-0001/cams/c0/frames/000001.jpg: unexpected (has_image is false)"]


def test_a_jpeg_of_the_wrong_size_is_reported(tmp_path: Path) -> None:
    problems = check_dataset(write_dataset(tmp_path, size=(W + 1, H)))
    assert problems == [f"episodes/ep-0001/cams/c0/frames/000000.jpg: size {W + 1}x{H}, camera says {W}x{H}"]


def lines_with(first_person: dict) -> list[dict]:
    lines = label_lines()
    lines[0]["people"] = [first_person]
    return lines


LABELS = "episodes/ep-0001/cams/c0/labels.jsonl"


def test_a_box_outside_the_image_is_reported(tmp_path: Path) -> None:
    problems = check_dataset(write_dataset(tmp_path, lines=lines_with(person(bbox=(20.0, 10.0, W + 5.0, 40.0)))))
    assert problems == [f"{LABELS}:1: pid 1: bbox [20.0, 10.0, {W + 5.0}, 40.0] not inside {W}x{H}"]


def test_an_inverted_box_is_reported(tmp_path: Path) -> None:
    problems = check_dataset(write_dataset(tmp_path, lines=lines_with(person(bbox=(40.0, 10.0, 20.0, 40.0)))))
    assert problems == [f"{LABELS}:1: pid 1: bbox [40.0, 10.0, 20.0, 40.0] not inside {W}x{H}"]


def test_a_visible_keypoint_outside_the_image_is_reported(tmp_path: Path) -> None:
    kp = [[30.0, 20.0, 2]] * 16 + [[30.0, H + 3.0, 2]]
    problems = check_dataset(write_dataset(tmp_path, lines=lines_with(person(kp=kp))))
    assert problems == [f"{LABELS}:1: pid 1: kp 16 has vis 2 but lies outside the image"]


def test_an_outside_keypoint_inside_the_image_is_reported(tmp_path: Path) -> None:
    kp = [[30.0, 20.0, 0]] + [[30.0, 20.0, 2]] * 16
    problems = check_dataset(write_dataset(tmp_path, lines=lines_with(person(kp=kp))))
    assert problems == [f"{LABELS}:1: pid 1: kp 0 has vis 0 but lies inside the image"]


def test_a_nearly_invisible_person_is_reported(tmp_path: Path) -> None:
    p = person()
    p["visible_frac"] = 0.04
    problems = check_dataset(write_dataset(tmp_path, lines=lines_with(p)))
    assert problems == [f"{LABELS}:1: pid 1: visible_frac 0.04 < 0.05 (should be left out)"]


def test_an_episode_missing_from_the_splits_is_reported(tmp_path: Path) -> None:
    manifest = copy.deepcopy(MANIFEST)
    manifest["splits"] = {"train": [], "val": [], "test": []}
    problems = check_dataset(write_dataset(tmp_path, manifest=manifest))
    assert problems == ["episodes/ep-0001: not listed in manifest splits"]


def test_a_split_episode_without_a_folder_is_reported(tmp_path: Path) -> None:
    manifest = copy.deepcopy(MANIFEST)
    manifest["splits"]["val"] = ["ep-0002"]
    problems = check_dataset(write_dataset(tmp_path, manifest=manifest))
    assert problems == ["manifest.json: split episode ep-0002 has no folder"]


def test_an_episode_id_that_differs_from_its_folder_is_reported(tmp_path: Path) -> None:
    write_dataset(tmp_path)
    ep = tmp_path / "episodes" / "ep-0001"
    ep.rename(tmp_path / "episodes" / "ep-9999")
    manifest = copy.deepcopy(MANIFEST)
    manifest["splits"]["train"] = ["ep-9999"]
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert check_dataset(tmp_path) == ["episodes/ep-9999/episode.json: episode_id is ep-0001"]


def test_a_time_that_does_not_match_the_frame_index_is_reported(tmp_path: Path) -> None:
    lines = label_lines()
    lines[1]["t"] = 0.5
    problems = check_dataset(write_dataset(tmp_path, lines=lines))
    assert problems == [f"{LABELS}:2: t 0.5 but frame_idx 1 at 10.0 fps means 0.1"]


def test_has_image_off_the_image_every_pattern_is_reported(tmp_path: Path) -> None:
    lines = label_lines()
    lines[0]["has_image"] = False
    problems = check_dataset(write_dataset(tmp_path, lines=lines, images=()))
    assert problems == [f"{LABELS}:1: has_image false but image_every 2 puts an image on frame 0"]


def test_a_camera_with_its_own_image_every_is_checked_against_it(tmp_path: Path) -> None:
    episode = copy.deepcopy(EPISODE)
    episode["cameras"][0]["image_every"] = 1
    lines = label_lines()
    lines[1]["has_image"] = True
    assert check_dataset(write_dataset(tmp_path, episode=episode, lines=lines, images=(0, 1))) == []


def test_a_clip_with_the_wrong_number_of_frames_is_reported(tmp_path: Path) -> None:
    problems = check_dataset(write_dataset(tmp_path, lines=label_lines()[:1]))
    assert problems == [f"{LABELS}: 1 label lines, duration_s 0.2 at 10.0 fps means 2"]


def test_a_person_that_jumps_across_the_ground_is_reported(tmp_path: Path) -> None:
    lines = label_lines()
    lines[1]["people"] = [person(ground=(5.0, 0.0))]
    problems = check_dataset(write_dataset(tmp_path, lines=lines))
    assert problems == [f"{LABELS}:2: pid 1 moved 5.0 m in 0.1 s (> 10 m/s): two people share a pid?"]


def test_cli_exits_0_on_a_valid_dataset(tmp_path: Path, capsys) -> None:
    from fp_contracts.check_dataset import main

    assert main([str(write_dataset(tmp_path / "ds"))]) == 0
    assert "OK" in capsys.readouterr().out


def test_cli_exits_1_and_prints_problems(tmp_path: Path, capsys) -> None:
    from fp_contracts.check_dataset import main

    assert main([str(write_dataset(tmp_path / "ds", images=()))]) == 1
    assert "000000.jpg: missing (has_image is true)" in capsys.readouterr().out


def test_draw_overlays_boxes_on_frames_with_images(tmp_path: Path) -> None:
    from fp_contracts.check_dataset import main

    out = tmp_path / "drawn"
    main([str(write_dataset(tmp_path / "ds")), "--draw", str(out)])

    drawn = out / "ep-0001" / "c0" / "000000.png"
    assert sorted(p.name for p in (out / "ep-0001" / "c0").iterdir()) == ["000000.png"]
    with Image.open(drawn) as img:
        top_edge = img.convert("RGB").getpixel((30, 10))  # on the box's top edge (y1 = 10)
    assert top_edge != (90, 120, 160)
