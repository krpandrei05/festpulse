"""Analyzer registry (docs/architecture.md §12): "name@version" -> a ready analyzer.

    from festpulse_ml.registry import load, load_many
    fallen = load("lying-persistence@1")
    central = load_many(os.environ["FP_CENTRAL_ANALYZERS"])   # "a@1,b@1,..."

Which analyzer runs where is configuration only. To add one, put its class in
festpulse_ml/rules/ (rules) or festpulse_ml/models/ (trained models, weights next to their
card in ml/models/<name>/<version>/) and add one line to ENTRIES. Modules are imported only
when loaded, so a service pays only for what it runs.
"""

from __future__ import annotations

import importlib
from typing import Any

ENTRIES: dict[str, str] = {
    "lying-persistence@1": "festpulse_ml.rules.lying_persistence:LyingPersistence",
    "asym-motion@1": "festpulse_ml.rules.asym_motion:AsymMotion",
    "cyclic-motion@1": "festpulse_ml.rules.cyclic_motion:CyclicMotion",
    "intrusion-polygon@1": "festpulse_ml.rules.intrusion_polygon:IntrusionPolygon",
    "density-threshold@1": "festpulse_ml.rules.density_threshold:DensityThreshold",
    "hole-events@1": "festpulse_ml.rules.holes:HoleEvents",
}


def available() -> list[str]:
    return sorted(ENTRIES)


def load(ref: str, **params: Any):
    """An analyzer instance; params override its defaults (thresholds, windows)."""
    ref = ref.strip()
    if "@" not in ref:
        raise ValueError(f"{ref!r}: expected name@version, e.g. lying-persistence@1")
    if ref not in ENTRIES:
        raise KeyError(f"{ref!r} is not registered; available: {', '.join(available())}")
    module, cls = ENTRIES[ref].split(":")
    return getattr(importlib.import_module(module), cls)(**params)


def load_many(spec: str) -> list:
    """The comma-separated form of FP_EDGE_ANALYZERS / FP_CENTRAL_ANALYZERS, in order."""
    return [load(ref) for ref in spec.split(",") if ref.strip()]
