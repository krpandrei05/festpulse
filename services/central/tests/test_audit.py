"""The append-only, hash-chained audit log (docs/architecture.md section 6.4, item 9)."""

import json

from fp_central.audit import AuditEntry, AuditLog, verify

SYSTEM = {"role": "system"}


def entry(ts, action="incident_raised", **data):
    return AuditEntry(ts=ts, actor=SYSTEM, action=action, incident_id="inc-1", data=data)


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_each_entry_is_chained_to_the_one_before(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)

    log.append(entry(1000, type="fight"))
    log.append(entry(2000, "confirm"))

    first, second = lines(path)
    assert set(first) == {"seq", "ts", "actor", "action", "incident_id", "data", "prev_hash", "hash"}
    assert [first["seq"], second["seq"]] == [1, 2]
    assert first["prev_hash"] == "0" * 64
    assert second["prev_hash"] == first["hash"]
    assert len(first["hash"]) == 64
    assert verify(path)


def test_an_edited_or_removed_line_is_detected(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    for ts in (1000, 2000, 3000):
        log.append(entry(ts))
    original = path.read_text(encoding="utf-8").splitlines(keepends=True)

    path.write_text("".join(original).replace("2000", "2001"), encoding="utf-8")
    assert not verify(path)
    path.write_text(original[0] + original[2], encoding="utf-8")
    assert not verify(path)


def test_a_restarted_node_continues_the_chain(tmp_path):
    path = tmp_path / "audit.jsonl"
    AuditLog(path).append(entry(1000))

    AuditLog(path).append(entry(2000))

    assert [e["seq"] for e in lines(path)] == [1, 2]
    assert verify(path)
