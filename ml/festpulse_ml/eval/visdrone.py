"""VisDrone-DET reading for the G0 baseline (docs/plan.md, ML quality gates).

VisDrone-DET annotations are text lines `x, y, w, h, score, category, truncation, occlusion`.
Category 0 marks an ignored region: detections there are neither hits nor false alarms.
Categories 1 (pedestrian) and 2 (people: sitting, lying or otherwise not walking) are both
a person for FestPulse; every other category is dropped.
"""

from __future__ import annotations

BoxXYXY = tuple[float, float, float, float]

IGNORED_REGION = 0
PERSON_CATEGORIES = {1, 2}


def parse_visdrone(text: str) -> tuple[list[BoxXYXY], list[BoxXYXY]]:
    """Return (person boxes, ignored-region boxes) as pixel x1, y1, x2, y2."""
    people: list[BoxXYXY] = []
    ignored: list[BoxXYXY] = []
    for line in text.splitlines():
        fields = [f for f in line.strip().split(",") if f != ""]
        if not fields:
            continue
        x, y, w, h = (float(v) for v in fields[:4])
        category = int(fields[5])
        box = (x, y, x + w, y + h)
        if category == IGNORED_REGION:
            ignored.append(box)
        elif category in PERSON_CATEGORIES:
            people.append(box)
    return people, ignored
