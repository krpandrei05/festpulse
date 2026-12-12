"""Model cards and the weights next to them (docs/architecture.md §12).

A model lives in ml/models/<name>/<version>/: card.yaml is committed, the weights file
is git-ignored and fetched by scripts/fetch_weights.py from a GitHub release.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml


class WeightsError(Exception):
    """The weights next to a card are unusable: no hash to check, or the wrong file."""


def load_card(card_dir: Path) -> dict:
    return yaml.safe_load((Path(card_dir) / "card.yaml").read_text())


def weights_path(card_dir: Path) -> Path:
    return Path(card_dir) / load_card(card_dir)["weights"]["file"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_weights(card_dir: Path) -> bool:
    """True if the weights are present and match the card; False if absent; raises if wrong."""
    expected = load_card(card_dir)["weights"].get("sha256")
    if not expected:
        raise WeightsError(f"{card_dir}/card.yaml has no sha256 for its weights")
    path = weights_path(card_dir)
    if not path.exists():
        return False
    actual = sha256_file(path)
    if actual != expected:
        raise WeightsError(f"{path}: sha256 {actual} does not match the card ({expected})")
    return True
