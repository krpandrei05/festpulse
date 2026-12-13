"""Ground-point tracking (ids for the motion rules) and ByteTrack handing on detections."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))     # ml/, for demo.scenario

import numpy as np  # noqa: E402
from fp_contracts.ml import Box  # noqa: E402

from demo.scenario import drone_camera  # noqa: E402
from festpulse_ml.perception.bridge import Tracker  # noqa: E402
from festpulse_ml.perception.camera import Camera  # noqa: E402
from festpulse_ml.perception.ground_tracker import GroundTracker  # noqa: E402

C = drone_camera()
CAM = Camera.from_pose(C["intrinsics"], C["position"], C["rotation"])


def standing(x, y, k=0):
    u, v = CAM.to_pixel((x, y, 0.0))
    return Box(u - 10, v - 60, u + 10, v, 0.8 + 1e-7 * k, "person")


def lying(x, y, k=0):
    u, v = CAM.to_pixel((x, y, 0.0))
    return Box(u - 45, v - 18, u + 45, v, 0.8 + 1e-7 * k, "person")


def run(frames, dt=0.2):
    """frames: lists of (person, box); returns {person: set of track ids}."""
    tr, seen = GroundTracker(), {}
    for k, frame in enumerate(frames):
        boxes = [Box(b.x1, b.y1, b.x2, b.y2, 0.8 + 1e-7 * i, b.cls) for i, (_, b) in enumerate(frame)]
        for tid, b in tr.update(boxes, CAM, 1000 + k * dt):
            seen.setdefault(frame[int(round((b.conf - 0.8) / 1e-7))][0], set()).add(tid)
    return seen


def test_a_dense_crowd_keeps_its_ids_through_missed_detections():
    rng = np.random.default_rng(0)
    crowd = [(x * 0.6, 26 + y * 0.6) for x in range(-5, 5) for y in range(10)]
    frames = [[(i, standing(x, y)) for i, (x, y) in enumerate(crowd) if rng.random() > 0.05] for _ in range(50)]
    seen = run(frames)
    tracks_of = {}
    for person, ids in seen.items():
        for t in ids:
            tracks_of.setdefault(t, set()).add(person)
    assert all(len(people) == 1 for people in tracks_of.values())     # no id taken from a neighbour


def test_someone_falling_in_a_pit_keeps_one_id_while_runners_cross_the_spot():
    frames = []
    for k in range(40):
        t = k * 0.2
        faller = ("f", standing(0.0, 29.0 + 0.4 * k) if k < 10 else lying(0.0, 33.0))
        runner = ("r", standing(0.0 + 0.4 * (k - 25), 33.0))             # runs over the spot at k = 25
        frames.append([faller, runner] if k >= 15 else [faller])
    seen = run(frames)
    assert len(seen["f"]) <= 2 and len(seen["f"] & seen.get("r", set())) == 0


def test_bytetrack_hands_on_the_detection_not_its_smoothed_box():
    tr = Tracker()
    for k in range(6):
        box = Box(100 + 8 * (-1) ** k, 100, 120 + 8 * (-1) ** k, 160, 0.9, "person")
        out = tr.update([box])
        if out:
            assert out[0][1] is box
