"""Messages that break the v1 contract are rejected."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from fp_contracts.messages import MESSAGES

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples"


def golden(kind: str) -> dict:
    return json.loads((EXAMPLES_DIR / f"{kind}.json").read_text(encoding="utf-8"))


def with_v2(d: dict) -> dict:
    return {**d, "v": 2}


def without_ts(d: dict) -> dict:
    return {k: val for k, val in d.items() if k != "ts"}


def unknown_incident_type(d: dict) -> dict:
    return {**d, "type": "stampede"}


def unknown_role(d: dict) -> dict:
    return {**d, "role": "dj"}


def sixteen_keypoints(d: dict) -> dict:
    track = {**d["tracks"][0], "kp": [[0.0, 0.0, 0.0]] * 16}
    return {**d, "tracks": [track]}


def unknown_command(d: dict) -> dict:
    return {**d, "cmd": "delete"}


@pytest.mark.parametrize(
    ("kind", "break_it"),
    [
        ("frame_tracks", with_v2),
        ("incident", without_ts),
        ("candidate", unknown_incident_type),
        ("incident", unknown_incident_type),
        ("alert", unknown_role),
        ("frame_tracks", sixteen_keypoints),
        ("command", unknown_command),
    ],
    ids=lambda x: x if isinstance(x, str) else x.__name__,
)
def test_contract_violation_is_rejected(kind: str, break_it) -> None:
    with pytest.raises(ValidationError):
        MESSAGES[kind].model_validate(break_it(golden(kind)))
