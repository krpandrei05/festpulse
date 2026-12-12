# festpulse_ml

ML for FestPulse, owned by Solomon (S), the teammate. Interfaces: `docs/architecture.md` §12; gates: `docs/plan.md` (ML quality gates).

## Local setup (CPU, for tests and tooling)

```bash
python3 -m venv ml/.venv
ml/.venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
ml/.venv/bin/pip install -e "ml[yolo,dev]"
ml/.venv/bin/pip install -e contracts/python    # fp_contracts: shared types (architecture §12)
cd ml && .venv/bin/pytest
```

## GPU runs

On Kaggle (GPU T4 x2, Internet on, secret `GITHUB_TOKEN` attached): upload a notebook from `ml/notebooks/`; it clones the repo and runs scripts from `ml/scripts/`.

- `notebooks/g0_baseline.ipynb`: G0, pretrained `yolo11n` on VisDrone-DET val, person only, day and night, at 640 and 1280.

## Analyzers and rule twins

`festpulse_ml.registry.load("name@version")` returns a ready analyzer (`docs/architecture.md` §12); `load_many(os.environ["FP_CENTRAL_ANALYZERS"])` takes the comma-separated form. Registered rule twins (`festpulse_ml/rules/`), all pure and stateless, timed from `FrameObs.ts`, working without keypoints:

| name | for | signal |
|---|---|---|
| `lying-persistence@1` | fallen person | down (`person_down`, or a horizontal torso from close-camera keypoints) and still for ≥ 5 s |
| `asym-motion@1` | fight | 2–4 nearby tracks moving fast back and forth with few agitated around; or ≥ 3 tracks running away from one point (`evidence.flight = 1`) |
| `cyclic-motion@1` | moshpit (activity) | ≥ 5 agitated tracks: `normal` if circular or repeating, `incident` if someone is down ≥ 3 s inside or people flee from a point inside |
| `intrusion-polygon@1` | intrusion | a track's ground point inside a restricted polygon; one candidate per track |
| `density-threshold@1` | critical density (zone analyzer) | cells ≥ 4 people/m²: attention; ≥ 5 for 10 s, or counter-flow or turbulent motion: critical (`evidence.level` = 2 or 3) |

Thresholds are constructor parameters: `load("lying-persistence@1", min_down_s=8.0)`. `intrusion-polygon@1` needs the `restricted_areas` polygons from the host, `load("intrusion-polygon@1", areas=[...])`; without them it raises nothing. `density-threshold@1` also has `map_level(people_per_m2)` (`None`, `info` from 2, `attention` from 4) for central's density map. To add an analyzer, add one line to `ENTRIES` in `festpulse_ml/registry.py`.
