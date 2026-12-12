"""Stage context from a cue file: a stand-in for Andrei's stagectx (A11) in the demo.

The music position is the episode time plus an offset (looping over the track). Phases
are coarse and provisional: build_up in the 15 s before a drop, drop for 30 s after one,
breakdown otherwise. Readiness rises near and after a drop (architecture §6.5).
"""

from __future__ import annotations

import bisect
import json
from pathlib import Path

from fp_contracts.ml import StageContext

BUILD_S, DROP_S, ALERT_S = 15.0, 30.0, 30.0


class CueStage:
    def __init__(self, cue_file: str | Path, offset_s: float = 0.0, stage_id: str = "main"):
        data = json.loads(Path(cue_file).read_text(encoding="utf-8"))
        self.track_id, self.offset_s, self.stage_id = data["track_id"], offset_s, stage_id
        self.duration_s, self.bpm = float(data["duration_s"]), data.get("bpm")
        self.drops = sorted(c["t_s"] for c in data["cues"] if c["type"] == "drop")
        self.energy, self.energy_step = data.get("energy", []), data.get("energy_step_s", 0.1)

    def position(self, t: float) -> float:
        return (t + self.offset_s) % self.duration_s

    def __call__(self, t: float) -> StageContext:
        pos = self.position(t)
        i = bisect.bisect_right(self.drops, pos)
        since = pos - self.drops[i - 1] if i > 0 else None
        to_next = self.drops[i] - pos if i < len(self.drops) else None
        if to_next is not None and to_next <= BUILD_S:
            phase = "build_up"
        elif since is not None and since <= DROP_S:
            phase = "drop"
        else:
            phase = "breakdown" if since is not None else "intro"
        near = (to_next is not None and to_next <= ALERT_S)
        readiness = "maximum" if since is not None and since <= DROP_S else "elevated" if near else "normal"
        k = min(int(pos / self.energy_step), len(self.energy) - 1) if self.energy else -1
        return StageContext(self.stage_id, readiness, phase,
                            None if to_next is None else round(to_next, 1),
                            None if since is None else round(since, 1),
                            float(self.energy[k]) if k >= 0 else 0.0, self.bpm)
