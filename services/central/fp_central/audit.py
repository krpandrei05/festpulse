"""Append-only, hash-chained audit log, one JSONL file per node (docs/architecture.md 6.4).

Each line is {seq, ts, actor, action, incident_id, data, prev_hash, hash}. `hash` is the
SHA-256 of the other fields, `prev_hash` the hash of the line before, so changing or removing
a line breaks the chain. Lines cut off the end cannot be told from lines never written.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

FIRST_PREV = "0" * 64


@dataclass(frozen=True)
class AuditEntry:
    """What happened; the log numbers and chains it."""

    ts: int  # Unix epoch milliseconds
    actor: dict
    action: str
    incident_id: str | None = None
    data: dict = field(default_factory=dict)


def _digest(line: dict) -> str:
    body = {k: v for k, v in line.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _read(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        lines = _read(self.path)
        last = json.loads(lines[-1]) if lines else {"seq": 0, "hash": FIRST_PREV}
        self._seq, self._prev = last["seq"], last["hash"]

    def append(self, entry: AuditEntry) -> dict:
        line = {"seq": self._seq + 1, **asdict(entry), "prev_hash": self._prev}
        line["hash"] = _digest(line)
        with self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(line) + "\n")
        self._seq, self._prev = line["seq"], line["hash"]
        return line


def verify(path: str | Path) -> bool:
    """Whether every line is intact and in its place."""
    prev = FIRST_PREV
    for seq, text in enumerate(_read(Path(path)), start=1):
        try:
            line = json.loads(text)
            if line["seq"] != seq or line["prev_hash"] != prev or line["hash"] != _digest(line):
                return False
        except (json.JSONDecodeError, KeyError):
            return False
        prev = line["hash"]
    return True
