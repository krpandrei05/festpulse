"""Day/night split for real datasets that do not tag lighting (e.g. VisDrone-DET).

A frame is night when its mean brightness, averaged over pixels and channels, is at most
`max_mean_luma` (0-255). Averaging channels keeps the result the same for RGB and BGR.
The default threshold is a starting point, checked by eye on sample frames and reported
alongside the night numbers in docs/results.md.
"""

from __future__ import annotations

import numpy as np

DEFAULT_MAX_MEAN_LUMA = 60.0


def is_night(image: np.ndarray, max_mean_luma: float = DEFAULT_MAX_MEAN_LUMA) -> bool:
    return float(image.mean()) <= max_mean_luma
