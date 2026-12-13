"""Split a dataset's clips 50/50 into tuning and verification, by event type, with a fixed seed.

Written before any result is looked at: rules are tuned on `tuning` only, and the figures
reported are the ones on `verification`. Clips with drones above 100 m (held out by the
simulator, test split only) are a stratum of their own, so both halves get some.

    python ml/scripts/split_tuning.py ~/festpulse-recordings/fp-synth-v1 \
        --out ml/results/fp-synth-v1-split.yaml
    python ml/scripts/split_tuning.py ~/festpulse-recordings/fp-synth-v1 --kind still \
        --out ml/results/fp-synth-v1-split-stills.yaml
"""

from __future__ import annotations

import argparse
import random
from collections import defaultdict
from pathlib import Path

import yaml

from festpulse_ml.data.synth import SynthDataset


def stratum(ep) -> str:
    events = "+".join(sorted({e.type.value if hasattr(e.type, "value") else str(e.type)
                              for e in ep.events})) or "none"
    high = any(c.height_m > 100 for c in ep.cameras)
    return f"{events}{' high-drone' if high else ''}"


def split(ds: SynthDataset, seed: int, kind: str = "clip") -> dict:
    groups: dict[str, list[str]] = defaultdict(list)
    for eid in ds.episode_ids():
        ep = ds.episode(eid)
        if ep.kind == kind:
            groups[stratum(ep)].append(eid)
    rng = random.Random(seed)
    out = {"tuning": [], "verification": []}
    strata = {}
    for name in sorted(groups):
        ids = sorted(groups[name])
        rng.shuffle(ids)
        half = (len(ids) + rng.randint(0, 1)) // 2      # odd strata: a coin decides the extra one
        out["tuning"] += sorted(ids[:half])
        out["verification"] += sorted(ids[half:])
        strata[name] = {"tuning": half, "verification": len(ids) - half}
    return {"dataset": ds.manifest.dataset, "kind": kind, "seed": seed, "strata": strata,
            "tuning": sorted(out["tuning"]), "verification": sorted(out["verification"])}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--kind", choices=("clip", "still"), default="clip")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        raise SystemExit(f"{args.out} exists: a split is written once, before the results")
    s = split(SynthDataset(args.dataset), args.seed, args.kind)
    args.out.write_text(yaml.safe_dump(s, sort_keys=False), encoding="utf-8")
    print(yaml.safe_dump(s["strata"], sort_keys=False))


if __name__ == "__main__":
    main()
