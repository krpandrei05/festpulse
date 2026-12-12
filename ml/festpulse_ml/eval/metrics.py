"""Person-detection metrics for baselines: recall, precision and AP at IoU 0.5.

Matching is greedy per image: predictions in descending confidence each take the unmatched
person with the highest IoU, if that IoU reaches the threshold. A second box on an already
matched person is a false alarm. An unmatched box centred in an ignored region (VisDrone
category 0, e.g. an unlabelled crowd blob) is dropped, neither hit nor false alarm. AP is the all-point interpolated area under the
precision-recall curve, pooled over all images.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BoxXYXY = tuple[float, float, float, float]


@dataclass(frozen=True)
class ImageResult:
    preds: list[tuple[BoxXYXY, float]]  # (box, confidence)
    people: list[BoxXYXY]
    ignored: list[BoxXYXY] = field(default_factory=list)


@dataclass(frozen=True)
class DetectionMetrics:
    recall: float  # at conf_threshold
    precision: float  # at conf_threshold
    ap50: float  # over all confidences
    n_people: int
    n_preds: int  # at conf_threshold


def iou(a: BoxXYXY, b: BoxXYXY) -> float:
    iw = min(a[2], b[2]) - max(a[0], b[0])
    ih = min(a[3], b[3]) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union


def _match(image: ImageResult, iou_threshold: float) -> list[tuple[float, bool]]:
    """Return (confidence, is_hit) for every prediction of one image."""
    taken = [False] * len(image.people)
    out: list[tuple[float, bool]] = []
    for box, conf in sorted(image.preds, key=lambda p: -p[1]):
        best, best_iou = -1, iou_threshold
        for i, person in enumerate(image.people):
            if taken[i]:
                continue
            o = iou(box, person)
            if o >= best_iou:
                best, best_iou = i, o
        if best >= 0:
            taken[best] = True
            out.append((conf, True))
        elif not _centre_in_any(box, image.ignored):
            out.append((conf, False))
        # else: an unmatched box in an ignored region is dropped (VisDrone convention).
    return out


def _centre_in_any(box: BoxXYXY, regions: list[BoxXYXY]) -> bool:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return any(r[0] <= cx <= r[2] and r[1] <= cy <= r[3] for r in regions)


def _average_precision(scored: list[tuple[float, bool]], n_people: int) -> float:
    if n_people == 0:
        return 0.0
    hits = 0
    recalls: list[float] = []
    precisions: list[float] = []
    for rank, (_, is_hit) in enumerate(sorted(scored, key=lambda s: -s[0]), start=1):
        hits += is_hit
        recalls.append(hits / n_people)
        precisions.append(hits / rank)
    # Precision envelope: best precision at this recall or any higher recall.
    for i in range(len(precisions) - 2, -1, -1):
        precisions[i] = max(precisions[i], precisions[i + 1])
    ap, prev_recall = 0.0, 0.0
    for r, p in zip(recalls, precisions):
        ap += (r - prev_recall) * p
        prev_recall = r
    return ap


def detection_metrics(
    images: list[ImageResult], iou_threshold: float = 0.5, conf_threshold: float = 0.25
) -> DetectionMetrics:
    scored: list[tuple[float, bool]] = []
    n_people = 0
    for image in images:
        scored += _match(image, iou_threshold)
        n_people += len(image.people)
    kept = [hit for conf, hit in scored if conf >= conf_threshold]
    hits = sum(kept)
    return DetectionMetrics(
        recall=hits / n_people if n_people else 0.0,
        precision=hits / len(kept) if kept else 0.0,
        ap50=_average_precision(scored, n_people),
        n_people=n_people,
        n_preds=len(kept),
    )
