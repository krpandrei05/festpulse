"""person_down from the box's shape, for the demo, until the trained class (S8) exists.

Two views, chosen per box by how steeply the camera looks at it:
- shallow (fixed cameras, elevation < steep_deg): a box much wider than tall is down
  (width / height >= aspect_min);
- steep (drones): the box is measured on the ground. Across the view, a lying body is as
  long as a person is tall (>= across_min_m), a standing one only shoulder-wide. Along
  the view, a standing person's height also stretches the box (H x cot(elevation)), so
  that part is removed first, and what is left must be >= along_min_m.

Known blind spot: on a shallow view, a person lying along the camera's line of sight
has a narrow box, like a standing person, and is not marked. The rule twin
lying-persistence still needs a person_down track for 5 s, so a short miss is not lost.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from festpulse_ml.perception.camera import Camera


@dataclass(frozen=True)
class PostureRule:
    steep_deg: float = 45.0           # box elevation from which the ground rule applies
    aspect_min: float = 1.2           # shallow views: width / height
    across_min_m: float = 1.5         # steep views: ground width across the view
    along_min_m: float = 0.8          # steep views: ground length along the view minus standing height
    standing_height_m: float = 1.7

    def measure(self, box: tuple[float, float, float, float], camera: Camera) -> dict[str, float]:
        """The numbers the decision uses (also useful as evidence and for tuning)."""
        x1, y1, x2, y2 = box
        u, v = (x1 + x2) / 2, (y1 + y2) / 2
        out = {"aspect": (x2 - x1) / max(y2 - y1, 1e-6), "elevation_deg": camera.elevation_deg(u, v)}
        if out["elevation_deg"] >= self.steep_deg:
            left, right = camera.to_ground(x1, v), camera.to_ground(x2, v)
            bottom, top = camera.to_ground(u, y2), camera.to_ground(u, y1)
            if left and right:
                out["across_m"] = math.dist(left, right)
            if bottom and top:
                standing = self.standing_height_m / math.tan(math.radians(out["elevation_deg"]))
                out["along_excess_m"] = math.dist(bottom, top) - standing
        return out

    def is_down(self, box: tuple[float, float, float, float], camera: Camera) -> bool:
        m = self.measure(box, camera)
        if m["elevation_deg"] < self.steep_deg:
            return m["aspect"] >= self.aspect_min
        return (m.get("across_m", 0.0) >= self.across_min_m
                or m.get("along_excess_m", 0.0) >= self.along_min_m)
