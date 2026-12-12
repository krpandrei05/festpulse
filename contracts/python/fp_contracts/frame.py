"""Binary frame envelope (docs/architecture.md section 7.4).

Used by dev/cam/{sensor}/frame and fp/sensor/{sensor}/view:

    [uint32 big-endian header length N][N bytes UTF-8 JSON header][JPEG bytes]

This is the reference implementation; the simulator's C# writer must match it.
"""

from fp_contracts.messages import FrameHeader

_LEN_BYTES = 4


def encode_frame(header: FrameHeader, jpeg: bytes) -> bytes:
    header_json = header.model_dump_json(exclude_unset=True).encode("utf-8")
    return len(header_json).to_bytes(_LEN_BYTES, "big") + header_json + jpeg


def decode_frame(data: bytes) -> tuple[FrameHeader, bytes]:
    """Split an envelope into its header and JPEG bytes. Raises ValueError if malformed."""
    if len(data) < _LEN_BYTES:
        raise ValueError(f"frame too short for its length prefix: {len(data)} bytes")
    n = int.from_bytes(data[:_LEN_BYTES], "big")
    end = _LEN_BYTES + n
    if len(data) < end:
        raise ValueError(f"header length {n} exceeds the {len(data) - _LEN_BYTES} bytes after the prefix")
    header = FrameHeader.model_validate_json(data[_LEN_BYTES:end])  # ValidationError is a ValueError
    return header, data[end:]
