"""Stage-audio cue files (ticket S6, architecture §6.5).

    # rule output for one track (needs ffmpeg on PATH)
    python ml/scripts/cues.py rule path/to/track.mp3 --track-id neon-rush --out-dir config/cues
    # then copy <id>.rule.json to <id>.json and correct its "cues" by ear

    # rule-vs-hand gap, one JSON line per (track, cue type) present in the hand file
    python ml/scripts/cues.py gap config/cues --tol 1.0
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import subprocess
import time
from pathlib import Path

import numpy as np

from festpulse_ml.cues import compare_cues, from_cue_file, to_cue_file
from festpulse_ml.rules.audio_energy_onsets import AudioEnergyOnsets

SR = 22050


def decode(path: Path, sr: int = SR) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def cmd_rule(args: argparse.Namespace) -> None:
    rule = AudioEnergyOnsets()
    audio = decode(args.audio)
    t0 = time.perf_counter()
    a = dataclasses.replace(rule.analyze_track(audio, SR), track_id=args.track_id)
    took = time.perf_counter() - t0
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{args.track_id}.rule.json"
    out.write_text(json.dumps(to_cue_file(a, source=f"{rule.name}@{rule.version}")) + "\n")
    print(f"{out}: {a.duration_s:.1f} s, {a.bpm} BPM, {took:.2f} s to analyse")
    for c in a.cues:
        print(f"  {c.t_s:7.2f}  {c.type:<9}  {c.label}")


def cmd_gap(args: argparse.Namespace) -> None:
    for rule_path in sorted(args.cue_dir.glob("*.rule.json")):
        hand_path = rule_path.with_name(rule_path.name.replace(".rule.json", ".json"))
        if not hand_path.exists():
            print(f"# {hand_path} missing, skipped")
            continue
        rule = from_cue_file(json.loads(rule_path.read_text()))
        hand = from_cue_file(json.loads(hand_path.read_text()))
        checked = {c.type for c in hand.cues}    # types the hand file checked; others not scored
        for kind, gap in compare_cues(rule, hand, args.tol).items():
            if kind not in checked:
                continue
            print(json.dumps({"track_id": hand.track_id, "type": kind, "tol_s": args.tol,
                              "bpm_rule": rule.bpm, "bpm_hand": hand.bpm, **dataclasses.asdict(gap)}))


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(required=True)
    r = sub.add_parser("rule", help="run audio-energy-onsets@1 on one track")
    r.add_argument("audio", type=Path)
    r.add_argument("--track-id", required=True)
    r.add_argument("--out-dir", type=Path, default=Path("config/cues"))
    r.set_defaults(func=cmd_rule)
    g = sub.add_parser("gap", help="rule vs. hand cues for every track in a folder")
    g.add_argument("cue_dir", type=Path)
    g.add_argument("--tol", type=float, default=1.0)
    g.set_defaults(func=cmd_gap)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
