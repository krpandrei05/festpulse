"""Is the crowd drawn? Per image of a simulator dataset: mean |Laplacian| inside the boxes of
standing people (visible_frac >= 0.3) and outside every box.

fp-synth-v1: the baked crowd is missing from every frame 000000 (all stills, and the first
image of 38 of 40 clips): inside ~1, as bare ground; drawn crowds give 5-9. Nothing falls
between 2 and 5. Usage:

    python ml/scripts/crowd_check.py <dataset root> <out.jsonl> [episode ids...]
"""
import json, sys
from pathlib import Path
import cv2, numpy as np
from festpulse_ml.data.synth import SynthDataset
ds = SynthDataset(Path(sys.argv[1])); only = sys.argv[3:] or None
out = open(sys.argv[2], "w")
for split, ids in ds.manifest.splits.items():
    for eid in ids:
        if only and eid not in only: continue
        ep = ds.episode(eid)
        for cam in ep.cameras:
            for line in ds.labels(eid, cam.sensor_id):
                if not line.has_image: continue
                im = cv2.imread(str(ds.image_path(eid, cam.sensor_id, line.frame_idx)), cv2.IMREAD_GRAYSCALE)
                lap = np.abs(cv2.Laplacian(cv2.GaussianBlur(im, (3, 3), 0), cv2.CV_32F))
                inside = np.zeros(im.shape, bool); anyb = np.zeros(im.shape, bool)
                h, w = im.shape
                for p in line.people:
                    x1, y1, x2, y2 = (int(max(0, min(v, lim))) for v, lim in zip(p.bbox, (w, h, w, h)))
                    anyb[y1:y2, x1:x2] = True
                    if p.posture != "down" and p.visible_frac >= 0.3: inside[y1:y2, x1:x2] = True
                down = [p for p in line.people if p.posture == "down"]
                rec = {"split": split, "ep": eid, "kind": ep.kind, "cam": cam.sensor_id, "cam_kind": cam.kind,
                       "frame": line.frame_idx, "t": line.t, "standing": int(sum(p.posture != "down" for p in line.people)),
                       "down": len(down), "down_vis": int(sum(p.visible_frac >= 0.3 for p in down)),
                       "in": float(lap[inside].mean()) if inside.any() else None,
                       "out": float(lap[~anyb].mean()) if (~anyb).sum() > 5000 else None,
                       "in_frac": float(inside.mean())}
                out.write(json.dumps(rec) + "\n")
        ds.labels.cache_clear()
