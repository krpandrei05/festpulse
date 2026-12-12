"""Binary frame envelope (docs/architecture.md section 7.4):
[uint32 big-endian header length N][N bytes UTF-8 JSON header][JPEG bytes]."""

import json
from pathlib import Path

import pytest

from fp_contracts.frame import decode_frame, encode_frame
from fp_contracts.messages import FrameHeader

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples"
JPEG = b"\xff\xd8\xff\xe0fake-jpeg-body\xff\xd9"


def golden_header() -> FrameHeader:
    data = json.loads((EXAMPLES_DIR / "frame_header.json").read_text(encoding="utf-8"))
    return FrameHeader.model_validate(data)


def test_decodes_a_hand_built_envelope() -> None:
    header_json = (EXAMPLES_DIR / "frame_header.json").read_bytes()
    data = len(header_json).to_bytes(4, "big") + header_json + JPEG

    header, jpeg = decode_frame(data)

    assert header == golden_header()
    assert jpeg == JPEG


def test_encoded_envelope_starts_with_big_endian_header_length() -> None:
    data = encode_frame(golden_header(), JPEG)

    n = int.from_bytes(data[:4], "big")
    assert json.loads(data[4 : 4 + n].decode("utf-8"))["sensor_id"] == "cam-foh-1"
    assert data[4 + n :] == JPEG


def test_round_trip() -> None:
    assert decode_frame(encode_frame(golden_header(), JPEG)) == (golden_header(), JPEG)


@pytest.mark.parametrize(
    "data",
    [b"", b"\x00\x00", (100).to_bytes(4, "big") + b'{"v": 1}'],
    ids=["empty", "short-length", "header-longer-than-data"],
)
def test_truncated_envelope_is_rejected(data: bytes) -> None:
    with pytest.raises(ValueError):
        decode_frame(data)
