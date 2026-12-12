"""YOLO detection labels: one line per object, `class cx cy w h`, normalised to 0-1."""

from __future__ import annotations

BoxXYXY = tuple[float, float, float, float]

PERSON_CLASS = 0


def to_yolo_lines(boxes: list[BoxXYXY], width: int, height: int, cls: int = PERSON_CLASS) -> list[str]:
    """Pixel x1, y1, x2, y2 boxes -> YOLO lines, clipped to the image; empty boxes dropped."""
    lines = []
    for x1, y1, x2, y2 in boxes:
        x1, x2 = max(0.0, x1), min(float(width), x2)
        y1, y2 = max(0.0, y1), min(float(height), y2)
        if x2 <= x1 or y2 <= y1:
            continue
        cx, cy = (x1 + x2) / 2 / width, (y1 + y2) / 2 / height
        w, h = (x2 - x1) / width, (y2 - y1) / height
        lines.append(f"{cls} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
    return lines
