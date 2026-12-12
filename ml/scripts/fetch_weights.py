"""Download a model's weights from its GitHub release and check them against the card.

Usage (from the repo root, with `gh` logged in; the repo is private):
    python ml/scripts/fetch_weights.py ml/models/fp-person-det/0.1.0
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from festpulse_ml.weights import check_weights, load_card, weights_path

REPO = "krpandrei05/festpulse"


def fetch(card_dir: Path, repo: str = REPO) -> Path:
    if check_weights(card_dir):
        return weights_path(card_dir)
    w = load_card(card_dir)["weights"]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["gh", "release", "download", w["release"], "--repo", repo,
                        "--pattern", w["asset"], "--dir", tmp], check=True)
        Path(tmp, w["asset"]).replace(weights_path(card_dir))
    if not check_weights(card_dir):
        sys.exit(f"download did not produce {weights_path(card_dir)}")
    return weights_path(card_dir)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("card_dir", type=Path, nargs="+", help="e.g. ml/models/fp-person-det/0.1.0")
    p.add_argument("--repo", default=REPO)
    args = p.parse_args()
    for card_dir in args.card_dir:
        print(fetch(card_dir, args.repo))


if __name__ == "__main__":
    main()
