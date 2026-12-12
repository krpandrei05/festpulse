"""Every golden example in contracts/examples/ must match its message model."""

import json
from pathlib import Path

import pytest

from fp_contracts.messages import MESSAGES

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples"
EXAMPLE_FILES = sorted(EXAMPLES_DIR.glob("*.json"))


# Every payload kind of docs/architecture.md section 7.2, written out by hand from
# the topic table (the binary frame is covered by its JSON header).
SECTION_7_KINDS = {
    # dev/
    "frame_header", "cam_rate", "drone_telemetry", "drone_command",
    "stage_timecode", "phone_gps",
    # fp/ zone, edge -> central
    "frame_tracks", "candidate", "sensor_status",
    # fp/ central -> apps
    "density_map", "people", "activity", "incident", "alert", "command",
    "mission_request", "zone_owner", "sensor_rate", "view_request",
    "clip_request", "dispatch", "team_position", "node_status", "client_error",
    # fp/ stage, drones, missions
    "stage_context", "stage_cue", "drone_state", "mission", "mission_decision",
    "coverage_patrol",
    # sim/ and demo/
    "truth_people", "truth_scenario", "demo_error",
}


def test_every_section_7_kind_has_a_model() -> None:
    assert set(MESSAGES) == SECTION_7_KINDS


def test_every_section_7_kind_has_a_golden_example() -> None:
    assert {p.stem for p in EXAMPLE_FILES} == SECTION_7_KINDS


@pytest.mark.parametrize("path", EXAMPLE_FILES, ids=lambda p: p.stem)
def test_golden_example_validates_and_round_trips(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    model = MESSAGES[path.stem].model_validate(data)
    # Round trip catches fields the model does not know: extra="ignore" drops them.
    assert model.model_dump(mode="json", exclude_unset=True) == data
