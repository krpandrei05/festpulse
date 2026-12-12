"""Score analyzers side by side on a simulator dataset (ticket S5, gate G3).

    python ml/scripts/eval_analyzers.py contracts/dataset-sample \
        --analyzers lying-persistence@1,asym-motion@1,cyclic-motion@1

One row per (analyzer, incident type): events, detected, recall, alarms, precision, time to
detect, false alarms per hour overall and on normal-moshpit episodes. A model and its rule
twin go in the same --analyzers list, e.g. fallen-person-tcn@0.2,lying-persistence@1.
Alarms follow the central's raising rule; see festpulse_ml/eval/analyzers.py.
"""

from __future__ import annotations

import argparse
import json

from festpulse_ml.data.synth import SynthDataset
from festpulse_ml.data.synth_windows import WindowNoise
from festpulse_ml.eval.analyzers import EvalConfig, evaluate, report_rows
from festpulse_ml.registry import load

COLUMNS = ["analyzer", "type", "events", "detected", "recall", "alarms", "precision",
           "ttd_median_s", "false_alarms_per_h", "false_alarms_per_h_normal_moshpit"]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("dataset")
    p.add_argument("--analyzers", required=True, help="comma-separated name@version")
    p.add_argument("--split", default=None, help="manifest split; default every episode")
    p.add_argument("--window-s", type=float, default=None, help="default: each analyzer's own")
    p.add_argument("--fps", type=float, default=5.0)
    p.add_argument("--drop", type=float, default=0.2)
    p.add_argument("--jitter-m", type=float, default=WindowNoise().ground_jitter_m)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--all-types", action="store_true", help="also types the analyzer is not for")
    p.add_argument("--jsonl", help="also write every row here")
    args = p.parse_args()

    cfg = EvalConfig(window_s=args.window_s, fps=args.fps, drop=args.drop, seed=args.seed,
                     split=args.split, noise=WindowNoise(ground_jitter_m=args.jitter_m))
    ds = SynthDataset(args.dataset)
    rows, own = [], {}
    for ref in [r.strip() for r in args.analyzers.split(",") if r.strip()]:
        analyzer = load(ref)
        # the types an analyzer is for; a moshpit analyzer has none and reports activities
        own[ref] = {getattr(t, "value", t) for t in analyzer.incident_types} or {"moshpit_incident"}
        rows += report_rows(ref, evaluate(ds, analyzer, cfg))
    if args.jsonl:
        with open(args.jsonl, "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
    shown = [r for r in rows if args.all_types or r["alarms"] or r["type"] in own[r["analyzer"]]]
    print("| " + " | ".join(COLUMNS) + " |\n|" + "---|" * len(COLUMNS))
    for r in shown:
        print("| " + " | ".join("–" if r[c] is None else str(r[c]) for c in COLUMNS) + " |")
    print(f"\nhours observed: {rows[0]['hours'] if rows else 0}, of which normal moshpit: "
          f"{rows[0]['normal_moshpit_hours'] if rows else 0}; jitter {args.jitter_m} m, "
          f"{args.fps} fps, drop {args.drop}, seed {args.seed}")


if __name__ == "__main__":
    main()
