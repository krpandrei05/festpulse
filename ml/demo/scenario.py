"""A synthetic demo episode seen by the sample's fixed camera (no Unity needed).

90 s at 10 fps, labels only: a crowd dancing in place, a circle pit in front of it, a
person falling in the crowd at 25 s, a short fight beside the crowd from 38 to 46 s,
and someone going down inside the pit at 55 s. Both falls lie across the camera's view (the
box-shape rule's good case). Replay it with --source labels.
"""

from __future__ import annotations

import math
from pathlib import Path

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.data.synth_writer import write_dataset

REPO = Path(__file__).resolve().parents[2]
EPISODE = "demo-pit"
PIT = (0.0, 13.0)
PIT_R, PIT_SPEED = 3.5, 2.0
CROWD_FALL_T, PIT_FALL_T = 25.0, 55.0
FIGHT_T = (38.0, 46.0)
FIGHT_AT = (11.0, 17.0)


def _sample_fixed_camera() -> dict:
    ds = SynthDataset(REPO / "contracts" / "dataset-sample")
    cam = {c.sensor_id: c for c in ds.episode("ep-0001").cameras}["c0"]
    line = ds.labels("ep-0001", "c0")[0]
    return {"kind": cam.kind, "intrinsics": cam.intrinsics.model_dump(), "height_m": cam.height_m,
            "position": list(line.pose.position), "rotation": list(line.pose.rotation)}


def _across(cam, x, y):
    return math.atan2(y - cam["position"][1], x - cam["position"][0]) + math.pi / 2


def write_demo(root: Path) -> tuple[Path, str]:
    cam = _sample_fixed_camera()
    people = {}
    k = 0
    for row, y in enumerate((20.0, 24.0, 28.0)):
        for col in range(8):
            x = -10.5 + 3.0 * col + (1.5 if row % 2 else 0.0)
            phase = 0.7 * k
            people[100 + k] = (lambda x, y, ph: lambda t: (x + 0.15 * math.sin(3.0 * t + ph), y, "upright"))(x, y, phase)
            k += 1
    fx, fy = people[102](CROWD_FALL_T)[:2]
    people[102] = (lambda x, y, sway: lambda t: (x, y, "down", _across(cam, x, y)) if t >= CROWD_FALL_T
                   else sway(t))(fx, fy, people[102])

    def circling(a0):
        return lambda t: (PIT[0] + PIT_R * math.cos(a0 + PIT_SPEED / PIT_R * t),
                          PIT[1] + PIT_R * math.sin(a0 + PIT_SPEED / PIT_R * t), "upright")
    for i in range(10):
        people[200 + i] = circling(2 * math.pi * i / 10)
    def brawler(x, y, phase):
        """Stands, then fast back-and-forth within about a metre while the fight lasts."""
        def f(t):
            if not FIGHT_T[0] <= t < FIGHT_T[1]:
                return (x, y, "upright")
            return (x + 0.5 * math.sin(2 * math.pi * 1.3 * t + phase),
                    y + 0.4 * math.cos(2 * math.pi * 1.7 * t + 2 * phase), "upright")
        return f
    people[400] = brawler(FIGHT_AT[0] - 0.4, FIGHT_AT[1], 0.0)
    people[401] = brawler(FIGHT_AT[0] + 0.4, FIGHT_AT[1], 2.0)
    gx, gy = people[200](PIT_FALL_T)[:2]
    people[200] = (lambda run: lambda t: (gx, gy, "down", _across(cam, gx, gy)) if t >= PIT_FALL_T
                   else run(t))(people[200])
    events = [
        {"type": "moshpit_normal", "t_start": 0.0, "t_end": PIT_FALL_T, "center": list(PIT),
         "radius_m": PIT_R + 1.0, "person_ids": list(range(200, 210))},
        {"type": "fallen_person", "t_start": CROWD_FALL_T, "t_end": 90.0, "person_ids": [102]},
        {"type": "moshpit_incident", "t_start": PIT_FALL_T, "t_end": 90.0, "center": list(PIT),
         "radius_m": PIT_R + 1.0, "person_ids": list(range(200, 210))},
        {"type": "fallen_person", "t_start": PIT_FALL_T, "t_end": 90.0, "person_ids": [200]},
        {"type": "fight", "t_start": FIGHT_T[0], "t_end": FIGHT_T[1], "person_ids": [400, 401]},
    ]
    write_dataset(root, {EPISODE: (people, events)}, duration_s=90.0, camera=cam)
    return root, EPISODE
