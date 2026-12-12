"""Write tiny §11 datasets from track functions, for harness tests (labels only, no images).

A person is a function t -> (x, y, posture) in site metres, or None when out of view;
(x, y, posture, yaw) also works, yaw in radians, for the lying direction.

With `camera` (a real pose, e.g. the sample's), boxes are the image boxes of a standing
(0.45 x 0.3 x 1.75 m) or lying (1.75 x 0.45 x 0.25 m) block, so the perception bridge's
box-shape rule can be exercised; without it, boxes are dummies.
"""

from __future__ import annotations

import itertools
import json
import math
from pathlib import Path
from typing import Callable

Person = Callable[[float], "tuple[float, float, str] | None"]


def body_box(cam, x, y, posture, yaw):
    length, width, height = (1.75, 0.45, 0.25) if posture == "down" else (0.45, 0.3, 1.75)
    ca, sa = math.cos(yaw), math.sin(yaw)
    pts = [cam.to_pixel((x + dl * ca - dw * sa, y + dl * sa + dw * ca, z))
           for dl, dw, z in itertools.product((-length / 2, length / 2), (-width / 2, width / 2),
                                              (0.0, height))]
    us, vs = [p[0] for p in pts], [p[1] for p in pts]
    return [round(min(us), 2), round(min(vs), 2), round(max(us), 2), round(max(vs), 2)]


def write_dataset(root: Path, episodes: dict[str, tuple[dict[int, Person], list[dict]]],
                  duration_s: float = 20.0, fps: float = 10.0, splits: dict | None = None,
                  camera: dict | None = None) -> Path:
    """episodes: id -> (people, events). One camera "c0" per episode: a dummy fixed camera at
    10 m, or `camera` = {"kind", "intrinsics", "height_m", "position", "rotation"}."""
    proj = None
    if camera:
        from festpulse_ml.perception.camera import Camera
        proj = Camera.from_pose(camera["intrinsics"], camera["position"], camera["rotation"])
    root.mkdir(parents=True, exist_ok=True)
    (root / "manifest.json").write_text(json.dumps({
        "label_schema": 1, "dataset": "fp-synth-test", "created": "2026-12-12T00:00:00Z",
        "sim_git_sha": "0" * 40, "generator_config": {}, "classes": ["person", "person_down"],
        "keypoint_format": "coco17", "splits": splits or {"test": sorted(episodes)}}))
    for ep_id, (people, events) in episodes.items():
        ep_dir = root / "episodes" / ep_id
        (ep_dir / "cams" / "c0").mkdir(parents=True, exist_ok=True)
        (ep_dir / "episode.json").write_text(json.dumps({
            "episode_id": ep_id, "kind": "clip", "seed": 0, "zone": "main-front",
            "duration_s": duration_s, "fps": fps, "image_every": 5,
            "conditions": {"time_of_day": "day"},
            "cameras": [{"sensor_id": "c0", "kind": camera["kind"] if camera else "fixed",
                         "modality": "rgb", "width": 1280, "height": 720,
                         "intrinsics": camera["intrinsics"] if camera else
                         {"fx": 600, "fy": 600, "cx": 640, "cy": 360},
                         "height_m": camera["height_m"] if camera else 10.0, "static_pose": None}],
            "events": events}))
        lines = []
        n = int(round(duration_s * fps))
        for k in range(n):
            t = round(k / fps, 3)
            ppl = []
            for pid, f in people.items():
                p = f(t)
                if p is None:
                    continue
                x, y, posture, yaw = (*p, 0.0) if len(p) == 3 else p
                bbox = body_box(proj, x, y, posture, yaw) if proj else [600.0, 300.0, 610.0, 320.0]
                ppl.append({"pid": pid, "bbox": bbox, "bbox_source": "bounds",
                            "visible_frac": 1.0, "ground": [x, y], "posture": posture,
                            "activity": "fallen" if posture == "down" else "idle"})
            lines.append({"frame_idx": k, "t": t, "has_image": False,
                          "pose": {"position": list(camera["position"]) if camera else [0.0, 0.0, 10.0],
                                   "rotation": list(camera["rotation"]) if camera else [0.0, 0.0, 0.0, 1.0]},
                          "people": ppl})
        (ep_dir / "cams" / "c0" / "labels.jsonl").write_text(
            "".join(json.dumps(line) + "\n" for line in lines))
    return root
