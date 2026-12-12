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
- `notebooks/finetune_visdrone.ipynb`: fine-tunes `yolo11n` on VisDrone-DET train (person only, ignored regions greyed, `scripts/build_visdrone_person.py`), then evaluates it with the G0 script.
- `notebooks/finetune_visdrone_colab.ipynb`: the same on Colab (one T4, outputs in Google Drive `MyDrive/festpulse/`), used for `fp-person-det` 0.1.0 at 640.

## Simulator data (fp-synth, `docs/architecture.md` §11)

- `festpulse_ml.data.synth.SynthDataset(root)`: manifest, episodes, `labels.jsonl` (parsed with A's `fp_contracts.dataset` models), image paths; `image_frames(split)` yields every frame with an image.
- `scripts/build_synth_yolo.py --src <dataset> --dst <out>`: two-class YOLO dataset (`posture == "down"` → `person_down`, sitting stays `person`); `--min-visible` drops barely visible people while boxes are `bounds`.
- `festpulse_ml.data.synth_windows.label_windows(...)`: `SensorWindow`s from labels for temporal models and rule twins, resampled to 5 fps with random drops, timed from the labels' `t`, with edge-like noise (`WindowNoise`: ground bias per track, jitter per frame, missed detections, class flips; keypoints optional). Known limit: at ≥ 0.15 m of per-frame jitter `asym-motion@1` sees fights in a calm crowd (measured on `contracts/dataset-sample/`); S11 measures the real jitter, S5 calibrates.

## Analyzers and rule twins

`festpulse_ml.registry.load("name@version")` returns a ready analyzer (`docs/architecture.md` §12); `load_many(os.environ["FP_CENTRAL_ANALYZERS"])` takes the comma-separated form. Registered rule twins (`festpulse_ml/rules/`), all pure and stateless, timed from `FrameObs.ts`, working without keypoints:

| name | for | signal |
|---|---|---|
| `lying-persistence@1` | fallen person | down (`person_down`, or a horizontal torso from close-camera keypoints) and still for ≥ 5 s |
| `asym-motion@1` | fight | 2–4 nearby tracks moving fast back and forth with few agitated around; or ≥ 3 tracks running away from one point (`evidence.flight = 1`) |
| `cyclic-motion@1` | moshpit (activity) | ≥ 5 agitated tracks: `normal` if circular or repeating, `incident` if someone is down ≥ 3 s inside or people flee from a point inside |
| `intrusion-polygon@1` | intrusion | a track's ground point inside a restricted polygon; one candidate per track |
| `density-threshold@1` | critical density (zone analyzer) | cells ≥ 4 people/m²: attention; ≥ 5 for 10 s, or counter-flow or turbulent motion held for 3 s: critical (`evidence.level` = 2 or 3) |

Thresholds are constructor parameters: `load("lying-persistence@1", min_down_s=8.0)`. `intrusion-polygon@1` needs the `restricted_areas` polygons from the host, `load("intrusion-polygon@1", areas=[...])`; without them (or with a polygon of fewer than 3 vertices) `load` raises `ValueError`, so it cannot be loaded through `load_many`. `density-threshold@1` also has `map_level(people_per_m2)` (`None`, `info` from 2, `attention` from 4) for central's density map. To add an analyzer, add one line to `ENTRIES` in `festpulse_ml/registry.py`.

## Evaluating analyzers (S5, gate G3)

```bash
ml/.venv/bin/python ml/scripts/eval_analyzers.py <dataset> --analyzers fallen-person-tcn@0.2,lying-persistence@1
```

Runs each analyzer at 2 Hz on label windows (`label_windows`, edge-like noise), turns candidates into alarms with the central's raising rule (same type within 5 m, gaps ≤ 2.5 s, raised after 1 s, as `services/central`), and prints per incident type: events, detected, recall, alarms, precision, median time to detect, false alarms per hour overall and on episodes with a normal moshpit (the main metric, DD §8). A moshpit analyzer is scored on its `incident` activities. `--jsonl` keeps every row for `docs/results.md`.

## Models and weights

Each delivered model lives in `ml/models/<name>/<version>/`: `card.yaml` (`docs/architecture.md` §12) is committed, the weights are git-ignored and attached to a GitHub release. From the repo root, with `gh` logged in:

```bash
ml/.venv/bin/python ml/scripts/fetch_weights.py ml/models/fp-person-det/0.1.0
```

It downloads `weights.pt` next to the card and checks its sha256. `tests/test_detector_smoke.py` then loads every fetched detector and runs one image; it skips models whose weights are absent.

## Audio credits

Stage tracks used by the cue rule and the demo (list and checksums in `config/cues/tracks.yaml`):

- "Techno Festival Vol. 2" by Sascha Ende — ende.app License: CC BY 4.0 (ende.app/standard-license)
