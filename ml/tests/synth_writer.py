"""Write tiny §11 datasets from track functions, for harness tests (labels only, no images).

A person is a function t -> (x, y, posture) in site metres, or None when out of view.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

Person = Callable[[float], "tuple[float, float, str] | None"]


def write_dataset(root: Path, episodes: dict[str, tuple[dict[int, Person], list[dict]]],
                  duration_s: float = 20.0, fps: float = 10.0, splits: dict | None = None) -> Path:
    """episodes: id -> (people, events). One fixed camera "c0" at 10 m per episode."""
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
            "cameras": [{"sensor_id": "c0", "kind": "fixed", "modality": "rgb", "width": 1280,
                         "height": 720, "intrinsics": {"fx": 600, "fy": 600, "cx": 640, "cy": 360},
                         "height_m": 10.0, "static_pose": None}],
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
                x, y, posture = p
                ppl.append({"pid": pid, "bbox": [600.0, 300.0, 610.0, 320.0], "bbox_source": "bounds",
                            "visible_frac": 1.0, "ground": [x, y], "posture": posture,
                            "activity": "fallen" if posture == "down" else "idle"})
            lines.append({"frame_idx": k, "t": t, "has_image": False,
                          "pose": {"position": [0.0, 0.0, 10.0], "rotation": [0.0, 0.0, 0.0, 1.0]},
                          "people": ppl})
        (ep_dir / "cams" / "c0" / "labels.jsonl").write_text(
            "".join(json.dumps(line) + "\n" for line in lines))
    return root
