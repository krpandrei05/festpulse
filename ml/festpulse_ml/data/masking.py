"""Hide regions a dataset marks as unlabelled (VisDrone ignored regions) before training.

Unlabelled people left visible would be learned as background. Filling the region with
the letterbox grey Ultralytics pads with removes them from both positives and negatives.
"""

from __future__ import annotations

import math

import numpy as np

BoxXYXY = tuple[float, float, float, float]

FILL = 114


def mask_regions(image: np.ndarray, regions: list[BoxXYXY]) -> np.ndarray:
    """Return a copy with every region filled; partial pixels at the edges are covered."""
    out = image.copy()
    h, w = out.shape[:2]
    for x1, y1, x2, y2 in regions:
        c1, r1 = max(0, math.floor(x1)), max(0, math.floor(y1))
        c2, r2 = min(w, math.ceil(x2)), min(h, math.ceil(y2))
        if c2 > c1 and r2 > r1:
            out[r1:r2, c1:c2] = FILL
    return out
