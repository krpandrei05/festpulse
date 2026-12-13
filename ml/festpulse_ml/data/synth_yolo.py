"""Simulator dataset -> Ultralytics YOLO detection dataset with two classes (§11, §19 point 1).

`posture == "down"` -> person_down; "upright" and "sitting" -> person. Sitting stays apart
in the labels, so a one-class detector plus a posture classifier needs no new export.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.data.yolo_format import to_yolo_lines

CLASSES = ("person", "person_down")


def class_of(posture: str) -> int:
    return 1 if posture == "down" else 0


def build_yolo(ds: SynthDataset, dst: str | Path, splits: list[str] | None = None,
               min_visible: float = 0.0, link: bool = False,
               crowd_drawn: dict[tuple[str, str, int], bool] | None = None) -> dict[str, dict[str, int]]:
    """Write <dst>/images/<split>/, <dst>/labels/<split>/ and <dst>/data.yaml.

    min_visible drops people with a smaller visible_frac (useful while boxes are
    `bounds`, which ignore occlusion). link=True symlinks images instead of copying.
    crowd_drawn, from crowd_check.py, {(episode, sensor, frame): drawn}: an image whose crowd
    was not drawn keeps only its people lying (every one: their visible_frac counts the
    undrawn crowd as cover), and is left out when it has none.
    Returns per split: images, boxes and person_down boxes written.
    """
    dst = Path(dst)
    splits = splits or [s for s, eps in ds.manifest.splits.items() if eps]
    counts = {}
    for split in splits:
        img_dir, lbl_dir = dst / "images" / split, dst / "labels" / split
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)
        n_img = n_box = n_down = 0
        for ep, cam, line, image in ds.image_frames(split):
            drawn = True if crowd_drawn is None else crowd_drawn[(ep.episode_id, cam.sensor_id, line.frame_idx)]
            if not drawn and not any(p.posture == "down" for p in line.people):
                continue
            stem = f"{ep.episode_id}_{cam.sensor_id}_{line.frame_idx:06d}"
            target = img_dir / f"{stem}{image.suffix}"
            if link:
                target.unlink(missing_ok=True)
                os.symlink(image.resolve(), target)
            else:
                shutil.copy2(image, target)
            rows = []
            for p in line.people:
                if not drawn and p.posture != "down":
                    continue
                if drawn and p.visible_frac < min_visible:
                    continue
                cls = class_of(p.posture)
                new = to_yolo_lines([p.bbox], cam.width, cam.height, cls=cls)
                rows += new
                n_down += len(new) * cls
            (lbl_dir / f"{stem}.txt").write_text("".join(r + "\n" for r in rows))
            n_img += 1
            n_box += len(rows)
        counts[split] = {"images": n_img, "boxes": n_box, "person_down": n_down}
    yaml = [f"path: {dst.resolve()}"] + [f"{s}: images/{s}" for s in splits]
    if "val" not in splits and "train" in splits:             # Ultralytics requires a val key
        yaml.append("val: images/train  # no val split was built: validating on train")
    yaml += ["names:"] + [f"  {i}: {name}" for i, name in enumerate(CLASSES)]
    (dst / "data.yaml").write_text("\n".join(yaml) + "\n")
    return counts
