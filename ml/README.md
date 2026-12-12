# festpulse_ml

ML for FestPulse, owned by the teammate (T). Interfaces: `docs/architecture.md` §12; gates: `docs/plan.md` (ML quality gates).

## Local setup (CPU, for tests and tooling)

```bash
python3 -m venv ml/.venv
ml/.venv/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
ml/.venv/bin/pip install -e "ml[yolo,dev]"
cd ml && .venv/bin/pytest
```

## GPU runs

On Kaggle (GPU T4 x2, Internet on, secret `GITHUB_TOKEN` attached): upload a notebook from `ml/notebooks/`; it clones the repo and runs scripts from `ml/scripts/`.

- `notebooks/g0_baseline.ipynb`: G0, pretrained `yolo11n` on VisDrone-DET val, person only, day and night, at 640 and 1280.
- `notebooks/finetune_visdrone.ipynb`: fine-tunes `yolo11n` on VisDrone-DET train (person only, ignored regions greyed, `scripts/build_visdrone_person.py`), then evaluates it with the G0 script.
