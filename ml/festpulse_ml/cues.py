"""Cue files (`config/cues/<track_id>.rule.json` and `<track_id>.json`) and the rule-vs-hand gap.

A cue file is a TrackAnalysis (architecture §12) as JSON:
    {"schema": 1, "track_id": "...", "source": "audio-energy-onsets@1" | "hand",
     "duration_s": 212.4, "bpm": 128.0,
     "cues": [{"t_s": 61.2, "type": "drop", "label": "drop 1"}, ...],
     "energy_step_s": 0.1, "energy": [0.12, ...]}
The hand file starts as a copy of the rule file; only "cues" (and "bpm" if wrong) are edited.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from festpulse_ml.contracts import Cue, TrackAnalysis

SCHEMA = 1


def to_cue_file(a: TrackAnalysis, source: str) -> dict:
    return {
        "schema": SCHEMA, "track_id": a.track_id, "source": source,
        "duration_s": float(a.duration_s), "bpm": float(a.bpm),
        "cues": [{"t_s": float(c.t_s), "type": c.type, "label": c.label} for c in a.cues],
        "energy_step_s": 0.1, "energy": [round(float(e), 3) for e in a.energy],
    }


def from_cue_file(doc: dict) -> TrackAnalysis:
    if doc.get("schema") != SCHEMA:
        raise ValueError(f"cue file schema {doc.get('schema')!r}, expected {SCHEMA}")
    return TrackAnalysis(
        track_id=doc["track_id"], duration_s=doc["duration_s"], bpm=doc["bpm"],
        cues=[Cue(c["t_s"], c["type"], c.get("label", "")) for c in doc["cues"]],
        energy=np.asarray(doc["energy"], dtype=np.float32))


@dataclass(frozen=True)
class CueGap:
    hits: int                        # hand cues with a rule cue of the same type within tolerance
    missed: int                      # hand cues the rule did not find
    extra: int                       # rule cues with no hand cue
    mean_abs_error_s: float | None   # over hits


def compare_cues(rule: TrackAnalysis, hand: TrackAnalysis, tol_s: float) -> dict[str, CueGap]:
    """Per cue type, match hand cues to rule cues one to one, closest pairs first."""
    gaps = {}
    for kind in sorted({c.type for c in rule.cues} | {c.type for c in hand.cues}):
        r = [c.t_s for c in rule.cues if c.type == kind]
        h = [c.t_s for c in hand.cues if c.type == kind]
        pairs = sorted((abs(a - b), i, j) for i, a in enumerate(r) for j, b in enumerate(h)
                       if abs(a - b) <= tol_s)
        used_r, used_h, errors = set(), set(), []
        for err, i, j in pairs:
            if i not in used_r and j not in used_h:
                used_r.add(i)
                used_h.add(j)
                errors.append(err)
        gaps[kind] = CueGap(hits=len(errors), missed=len(h) - len(errors), extra=len(r) - len(errors),
                            mean_abs_error_s=round(float(np.mean(errors)), 3) if errors else None)
    return gaps
