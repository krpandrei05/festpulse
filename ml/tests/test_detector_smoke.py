"""Smoke test: every detector card's weights load in Ultralytics and run one image.

Skipped when the weights have not been fetched (scripts/fetch_weights.py), so the CPU
suite stays fast on a clean checkout.
"""

from pathlib import Path

import pytest

from festpulse_ml.weights import check_weights, load_card, weights_path

MODELS = Path(__file__).resolve().parents[1] / "models"
DETECTORS = sorted(p.parent for p in MODELS.glob("*/*/card.yaml")
                   if load_card(p.parent)["kind"] == "detector")


@pytest.mark.parametrize("card_dir", DETECTORS, ids=lambda p: f"{p.parent.name}@{p.name}")
def test_detector_weights_load_and_run_one_image(card_dir):
    pytest.importorskip("ultralytics")
    if not load_card(card_dir)["weights"].get("sha256"):
        pytest.skip("not released yet: the card has no sha256")
    if not check_weights(card_dir):
        pytest.skip(f"weights not fetched: python ml/scripts/fetch_weights.py {card_dir}")
    from ultralytics import YOLO
    from ultralytics.utils import ASSETS

    card = load_card(card_dir)
    model = YOLO(str(weights_path(card_dir)))

    assert list(model.names.values()) == card["classes"]
    r = model.predict(str(ASSETS / "bus.jpg"), imgsz=card["imgsz"], device="cpu", verbose=False)[0]
    assert r.boxes is not None
    assert all(0 <= c < len(card["classes"]) for c in r.boxes.cls.int().tolist())
