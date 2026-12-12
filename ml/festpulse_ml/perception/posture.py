"""person_down from the box's shape, for the demo, until the trained class (S8) exists.

Two views, chosen per box by how steeply the camera looks at it:
- shallow (fixed cameras, elevation < steep_deg): a box much wider than tall is down
  (width / height >= aspect_min);
- steep (drones): the box is measured on the ground. Across the view, a lying body is as
  long as a person is tall (>= across_min_m), a standing one only shoulder-wide. Along
  the view, a standing person's height also stretches the box (H x cot(elevation)), so
  that part is removed first, and what is left must be >= along_min_m.

Wide is not enough: a standing person near the corners of a steep wide view is wide too
(perspective leans the body outward), and two standing people merged into one box are wide
and tall. So boxes are also compared with the box a standing person would make on the same
ground point (standing_width_m x standing_width_m x standing_height_m, projected):
- width_ratio >= min_width_ratio for the aspect and across tests (standing people measured
  0.89-1.0, bodies lying across or oblique 1.73-3.8, on views from 16° to 60°);
- on shallow views also height_ratio <= max_height_ratio (standing 0.94-1.0, merged
  standing people about 1, lying 0.22-0.90); not on steep views, where a lying body can be
  as tall in the image as a standing one seen from above.
The along test keeps neither: a body lying along a steep view is narrow and tall.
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
    standing_width_m: float = 0.45
    min_width_ratio: float = 1.5      # aspect / across: box width / a standing person's box width
    max_height_ratio: float = 0.9     # shallow views: box height / a standing person's box height

    def measure(self, box: tuple[float, float, float, float], camera: Camera) -> dict[str, float]:
        """The numbers the decision uses (also useful as evidence and for tuning)."""
        x1, y1, x2, y2 = box
        u, v = (x1 + x2) / 2, (y1 + y2) / 2
        out = {"aspect": (x2 - x1) / max(y2 - y1, 1e-6), "elevation_deg": camera.elevation_deg(u, v)}
        standing = self.standing_box(camera.to_ground(u, y2), camera)
        if standing is not None:
            out["width_ratio"] = (x2 - x1) / standing[0]
            out["height_ratio"] = (y2 - y1) / standing[1]
        if out["elevation_deg"] >= self.steep_deg:
            left, right = camera.to_ground(x1, v), camera.to_ground(x2, v)
            bottom, top = camera.to_ground(u, y2), camera.to_ground(u, y1)
            if left and right:
                out["across_m"] = math.dist(left, right)
            if bottom and top:
                standing = self.standing_height_m / math.tan(math.radians(out["elevation_deg"]))
                out["along_excess_m"] = math.dist(bottom, top) - standing
        return out

    def standing_box(self, feet, camera: Camera) -> tuple[float, float] | None:
        """Width and height in pixels of a standing person's box on this ground point."""
        if feet is None:
            return None
        r = self.standing_width_m / 2
        pts = [camera.to_pixel((feet[0] + dx, feet[1] + dy, z))
               for dx in (-r, r) for dy in (-r, r) for z in (0.0, self.standing_height_m)]
        if any(p is None for p in pts):
            return None
        us, vs = [p[0] for p in pts], [p[1] for p in pts]
        w, h = max(us) - min(us), max(vs) - min(vs)
        return (w, h) if w > 1e-6 and h > 1e-6 else None

    def is_down(self, box: tuple[float, float, float, float], camera: Camera) -> bool:
        m = self.measure(box, camera)
        wide = m.get("width_ratio", self.min_width_ratio) >= self.min_width_ratio
        if m["elevation_deg"] < self.steep_deg:
            short = m.get("height_ratio", 0.0) <= self.max_height_ratio
            return m["aspect"] >= self.aspect_min and wide and short
        return ((m.get("across_m", 0.0) >= self.across_min_m and wide)
                or m.get("along_excess_m", 0.0) >= self.along_min_m)
