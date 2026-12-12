import hashlib

import pytest

from festpulse_ml.weights import WeightsError, check_weights, load_card, weights_path

CARD = """\
name: fp-test-det
version: 0.1.0
kind: detector
classes: [person]
imgsz: 1280
weights:
  file: weights.pt
  release: fp-test-det-0.1.0
  asset: fp-test-det-0.1.0.pt
  sha256: {sha}
"""


def write_card(tmp_path, sha="null"):
    (tmp_path / "card.yaml").write_text(CARD.format(sha=sha))
    return tmp_path


def test_card_is_read_and_weights_live_next_to_it(tmp_path):
    card_dir = write_card(tmp_path)

    card = load_card(card_dir)

    assert card["name"] == "fp-test-det"
    assert card["classes"] == ["person"]
    assert weights_path(card_dir) == tmp_path / "weights.pt"


def test_missing_weights_are_not_ready(tmp_path):
    card_dir = write_card(tmp_path, sha="a" * 64)

    assert check_weights(card_dir) is False


def test_weights_matching_the_card_hash_are_ready(tmp_path):
    data = b"fake weights"
    card_dir = write_card(tmp_path, sha=hashlib.sha256(data).hexdigest())
    (tmp_path / "weights.pt").write_bytes(data)

    assert check_weights(card_dir) is True


def test_weights_with_another_hash_are_rejected(tmp_path):
    card_dir = write_card(tmp_path, sha="0" * 64)
    (tmp_path / "weights.pt").write_bytes(b"corrupt or stale")

    with pytest.raises(WeightsError, match="sha256"):
        check_weights(card_dir)


def test_a_card_without_a_hash_cannot_be_checked(tmp_path):
    card_dir = write_card(tmp_path, sha="null")

    with pytest.raises(WeightsError, match="no sha256"):
        check_weights(card_dir)
