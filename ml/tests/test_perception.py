"""Perception bridge: camera projection, person_down from box shape, tracking, FrameObs."""

import itertools
import math
import statistics
import sys
from pathlib import Path

import pytest
from fp_contracts.ml import Box

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.perception.bridge import (Perception, Tracker, episode_camera, ground_error_m,
                                            project)
from festpulse_ml.perception.camera import Camera
from festpulse_ml.perception.posture import PostureRule

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = SynthDataset(ROOT / "contracts" / "dataset-sample")
EP = SAMPLE.episode("ep-0001")
CAMS = {c.sensor_id: c for c in EP.cameras}          # c0 fixed 10 m, c1 drone 65 m
WEIGHTS = ROOT / "ml" / "models" / "fp-person-det" / "0.1.0" / "weights.pt"


def cam_at(sensor, k=0):
    line = SAMPLE.labels("ep-0001", sensor)[k]
    return episode_camera(CAMS[sensor], line.pose), line


def body_box(cam, x, y, length, width, height, yaw):
    """Image box of an upright 3D block standing on the ground at (x, y)."""
    ca, sa = math.cos(yaw), math.sin(yaw)
    pts = [cam.to_pixel((x + dl * ca - dw * sa, y + dl * sa + dw * ca, z))
           for dl, dw, z in itertools.product((-length / 2, length / 2), (-width / 2, width / 2),
                                              (0.0, height))]
    us, vs = [p[0] for p in pts], [p[1] for p in pts]
    return min(us), min(vs), max(us), max(vs)


def in_image(box, w=1280, h=720):
    return box[0] >= 0 and box[1] >= 0 and box[2] <= w and box[3] <= h


def standing(cam, x, y):
    return body_box(cam, x, y, 0.45, 0.3, 1.75, 0.0)


def lying(cam, x, y, yaw_to_view_deg):
    """A lying body; yaw 0 = along the camera's line of sight, 90 = across it."""
    base = math.atan2(y - cam.position[1], x - cam.position[0])
    return body_box(cam, x, y, 1.75, 0.45, 0.25, base + math.radians(yaw_to_view_deg))


# --- camera ----------------------------------------------------------------------------------

def test_pixel_to_ground_and_back_round_trips():
    cam, line = cam_at("c1")
    for p in line.people[:5]:
        u, v = cam.to_pixel((*p.ground, 0.0))
        assert cam.to_ground(u, v) == pytest.approx(p.ground, abs=1e-6)


def test_the_sample_cameras_have_the_pitch_the_simulator_set():
    assert cam_at("c0")[0].pitch_deg == pytest.approx(16.0, abs=0.5)
    assert cam_at("c1")[0].pitch_deg == pytest.approx(60.0, abs=0.5)


def test_a_ray_above_the_horizon_never_meets_the_ground():
    cam, _ = cam_at("c0")
    assert cam.to_ground(640.0, 0.0) is None


@pytest.mark.parametrize("sensor", ["c0", "c1"])
def test_unity_label_boxes_project_to_their_labelled_ground_position(sensor):
    errors, sigmas = [], []
    for line in SAMPLE.labels("ep-0001", sensor):
        cam = episode_camera(CAMS[sensor], line.pose)
        for p in line.people:
            ground, sigma = project(Box(*p.bbox, conf=1.0, cls="person"), cam)
            errors.append(math.dist(ground, p.ground))
            sigmas.append(sigma)
    assert statistics.median(errors) < 0.3 and max(errors) < 1.0
    assert sum(e <= s for e, s in zip(errors, sigmas)) / len(errors) > 0.9   # sigma is honest


# --- person_down from the box ----------------------------------------------------------------

@pytest.mark.parametrize("sensor", ["c0", "c1"])
def test_a_person_lying_across_the_view_is_marked_down_and_a_standing_one_is_not(sensor):
    cam, line = cam_at(sensor)
    rule = PostureRule()
    checked = 0
    for p in line.people:
        assert not rule.is_down(standing(cam, *p.ground), cam), p.pid
        for yaw in (60, 90, 120):
            box = lying(cam, *p.ground, yaw)
            if in_image(box):              # a camera only sees bodies inside its frame
                assert rule.is_down(box, cam), (p.pid, yaw)
                checked += 1
    assert checked >= 80


def test_from_the_drone_a_person_lying_along_the_view_is_mostly_marked():
    cam, line = cam_at("c1")
    marked = [PostureRule().is_down(lying(cam, *p.ground, 0), cam) for p in line.people]
    assert sum(marked) / len(marked) >= 0.5


def test_known_blind_spot_lying_along_a_fixed_cameras_view_looks_standing():
    cam, line = cam_at("c0")
    assert not any(PostureRule().is_down(lying(cam, *p.ground, 0), cam) for p in line.people)


@pytest.mark.parametrize("sensor", ["c0", "c1"])
def test_no_standing_person_in_the_unity_sample_is_marked_down(sensor):
    rule = PostureRule()
    for line in SAMPLE.labels("ep-0001", sensor):
        cam = episode_camera(CAMS[sensor], line.pose)
        assert not [p.pid for p in line.people if rule.is_down(p.bbox, cam)], line.frame_idx


def test_thresholds_are_configurable():
    cam, line = cam_at("c0")
    box = lying(cam, *line.people[0].ground, 90)
    assert PostureRule().is_down(box, cam)
    assert not PostureRule(aspect_min=10.0).is_down(box, cam)


# --- tracking and FrameObs -------------------------------------------------------------------

def test_two_people_walking_keep_their_track_ids():
    tracker = Tracker()
    seen = []
    for k in range(8):
        a = Box(100 + 4 * k, 100, 120 + 4 * k, 150, 0.9, "person")
        b = Box(400 - 4 * k, 300, 420 - 4 * k, 350, 0.8, "person")
        seen.append({round(box.x1): tid for tid, box in tracker.update([a, b])})
    ids = [set(s.values()) for s in seen if len(s) == 2]
    assert len(ids) >= 6 and all(i == ids[0] for i in ids) and len(ids[0]) == 2


def test_perception_turns_boxes_into_frame_obs_with_ground_and_person_down():
    cam, line = cam_at("c0")
    upright, flat = line.people[0], line.people[1]
    boxes = [Box(*upright.bbox, conf=0.9, cls="person"),
             Box(*lying(cam, *flat.ground, 90), conf=0.9, cls="person")]
    per = Perception(detector=lambda image: boxes, down_after_upright=False)   # lying from frame 0

    obs = [per.observe(None, ts=1000.0 + k / 5, frame_id=k, camera=cam) for k in range(3)][-1]

    assert obs.ts == pytest.approx(1000.4) and obs.frame_id == 2
    by_cls = {t.box.cls: t for t in obs.tracks}
    assert set(by_cls) == {"person", "person_down"}
    assert math.dist(by_cls["person"].ground, upright.ground) < 0.5
    assert math.dist(by_cls["person_down"].ground, flat.ground) < 1.0
    assert all(t.sigma_m > 0.3 for t in obs.tracks)


@pytest.mark.skipif(not WEIGHTS.exists(), reason="fp-person-det weights not fetched")
@pytest.mark.parametrize("sensor,imgsz", [("c0", 640), ("c1", 1280)])
def test_the_detector_on_unity_frames_gives_tracks_on_the_right_spot(sensor, imgsz):
    from festpulse_ml.perception.bridge import UltralyticsDetector
    per = Perception(detector=UltralyticsDetector(str(WEIGHTS), imgsz=imgsz))
    errors, ids, n = [], set(), 0
    for line in SAMPLE.labels("ep-0001", sensor):
        if not line.has_image:
            continue
        obs = per.observe(str(SAMPLE.image_path("ep-0001", sensor, line.frame_idx)),
                          ts=line.t, frame_id=line.frame_idx, camera=episode_camera(CAMS[sensor], line.pose))
        errors += ground_error_m(obs, line.people)
        ids |= {t.track_id for t in obs.tracks}
        n += 1
        assert not [t for t in obs.tracks if t.box.cls == "person_down"]   # everyone is upright
    assert statistics.median(errors) < 0.5
    assert len(ids) <= 1.3 * len(line.people)          # ids stay with their people over 20 frames


# --- person_down only after upright (shadows by day) -----------------------------------------

class _ScriptedTracker:
    """Returns the boxes given with fixed ids, frame by frame."""
    def __init__(self, frames):
        self.frames = iter(frames)

    def update(self, boxes):
        return next(self.frames)


def _cam_above():
    from festpulse_ml.perception.camera import Camera
    return Camera.from_pose({"fx": 800, "fy": 800, "cx": 640, "cy": 360}, (0.0, 0.0, 14.0),
                            (1.0, 0.0, 0.0, 0.0))          # straight down


def _down_flags(frames):
    from festpulse_ml.perception.bridge import Perception
    p = Perception(detector=lambda img: [], posture=None, tracker=_ScriptedTracker(frames))
    return [[t.box.cls == "person_down" for t in p.observe(None, k * 0.2, k, _cam_above()).tracks]
            for k in range(len(frames))]


UP = Box(630, 340, 650, 380, 0.8, "person")
DOWN = Box(620, 350, 660, 370, 0.8, "person_down")


def test_a_track_lying_from_its_first_frame_is_not_down_but_a_fall_is():
    assert _down_flags([[(1, DOWN)], [(1, DOWN)]]) == [[False], [False]]          # a shadow
    assert _down_flags([[(1, UP)], [(1, DOWN)]]) == [[False], [True]]              # a fall


def test_a_new_lying_track_where_an_upright_one_was_lost_is_a_fall():
    assert _down_flags([[(1, UP)], [(2, DOWN)]]) == [[False], [True]]              # id changed in the fall
    assert _down_flags([[(1, UP)], [(1, UP), (2, DOWN)]]) == [[False], [False, False]]   # still standing


# --- wide is not enough: compare with a standing person's box on the same spot ------------

def test_standing_people_in_the_corners_of_a_steep_wide_view_are_not_down():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # ml/, for demo.scenario
    from demo.scenario import drone_camera
    c = drone_camera()
    cam = Camera.from_pose(c["intrinsics"], c["position"], c["rotation"])
    rule = PostureRule()
    corners = [(x, y) for x in (-12.0, -10.0, 10.0, 12.0) for y in (19.0, 21.0, 23.0)]
    boxes = [standing(cam, x, y) for x, y in corners]
    assert [b for b in boxes if in_image(b) and rule.is_down(b, cam)] == []
    across = [lying(cam, x, y, 90) for x, y in corners]
    assert all(rule.is_down(b, cam) for b in across if in_image(b))


def test_two_standing_people_merged_into_one_box_are_not_down_from_a_fixed_camera():
    cam, line = cam_at("c0")
    rule = PostureRule()
    checked = 0
    for p in line.people:
        a = standing(cam, *p.ground)
        b = standing(cam, p.ground[0] + 0.6, p.ground[1])          # a neighbour, side by side
        merged = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
        if in_image(merged):
            checked += 1
            assert rule.measure(merged, cam)["aspect"] < 1.2 or not rule.is_down(merged, cam)
    assert checked >= 20
