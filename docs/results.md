# FestPulse – Results

Measured numbers only. Each entry says what was run, on what, and with which code, so it can be reproduced. Gates are defined in `docs/plan.md` (ML quality gates).

---

## G0 – Baseline: pretrained `yolo11n` on VisDrone-DET (12 Dec 2026)

**Setup**
- Model: Ultralytics `yolo11n.pt` (COCO-pretrained), class `person` only, no fine-tuning. 2.62M parameters.
- Data: VisDrone2019-DET **val** (548 drone images). Ground truth `person` = VisDrone `pedestrian` + `people`; ignored regions (category 0) are honoured: an unmatched box centred in one is neither a hit nor a false alarm.
- Metrics: our own code (`ml/festpulse_ml/eval/`, unit-tested), not `yolo val`, because of the class mapping and ignored regions. Greedy matching at IoU 0.5; AP50 is all-point interpolated over all confidences (predictions down to 0.001); recall and precision are at confidence 0.25.
- Night split: mean image brightness ≤ 60 (0–255), checked by eye; frames near the threshold are dusk rather than full night.
- Hardware: Kaggle, NVIDIA T4. `inference ms` is the median model forward pass at batch 1, without pre- and post-processing. It is **not** a Jetson figure.
- Code: `ml/scripts/g0_visdrone.py`, `ml/notebooks/g0_baseline.ipynb`, commit `5ffcdcf`.

| imgsz | lighting | images | people | recall@0.25 | precision@0.25 | AP50 | GFLOPs | inference ms (T4) |
|---:|:---|---:|---:|---:|---:|---:|---:|---:|
| 640 | all | 548 | 13,969 | 0.068 | 0.815 | 0.168 | 6.7 | 7.3 |
| 640 | day | 536 | 13,395 | 0.069 | 0.814 | 0.166 | 6.7 | 7.3 |
| 640 | night | 12 | 574 | 0.045 | 0.867 | 0.210 | 6.7 | 7.3 |
| 1280 | all | 548 | 13,969 | 0.216 | 0.847 | 0.385 | 27.4 | 10.3 |
| 1280 | day | 536 | 13,395 | 0.215 | 0.844 | 0.381 | 27.4 | 10.3 |
| 1280 | night | 12 | 574 | 0.228 | 0.903 | 0.497 | 27.4 | 10.3 |

**Reading**
- A COCO-pretrained nano model misses most people seen from a drone: at 640 it finds about 1 in 15 at the default threshold, at 1280 about 1 in 5. What it does find is mostly right (precision 0.82–0.85).
- Doubling the input size to 1280 more than doubles AP50 (0.168 → 0.385) for 4× the GFLOPs. This confirms on real data the small-person risk in `docs/architecture.md` §17 and §19 point 7.
- The night rows rest on 12 images and are **not conclusive**; VisDrone val has few night frames. Next: add VisDrone test-dev (1,610 images) for a larger night sample.
- **Numbers to beat at G2:** AP50 0.168 at 640 and 0.385 at 1280 on VisDrone val, person only.

**Still to do for G0:** VisDrone test-dev; DroneCrowd counting error.

---

## S6 – Stage cues: `audio-energy-onsets@1` vs. hand-checked drops (12 Dec 2026)

**What:** the cue rule run on one CC-BY track, compared with drops placed by ear (S). Only drops were checked by hand; build-ups and breakdowns are not scored.

**Track:** "Techno Festival Vol. 2" by Sascha Ende, CC BY 4.0, 204.7 s, sha256 in `config/cues/tracks.yaml`.

**Code:** commit `f1e42c0`.

```bash
ml/.venv/bin/python ml/scripts/cues.py rule ~/Music/festpulse/techno_festival.mp3 --track-id techno-festival --out-dir config/cues
ml/.venv/bin/python ml/scripts/cues.py gap config/cues --tol 2.0
```

| Track | Type | Hand | Rule | Hits (±2 s) | Missed | Extra | Mean abs. error (s) | BPM |
|:---|:---|---:|---:|---:|---:|---:|---:|---:|
| techno-festival | drop | 4 | 4 | 3 | 1 | 1 | 0.003 | 131.3 |

**Reading**
- The three drops with a bass entry (0:31, 1:22.6, 2:21.4) are found. The hand times of these three were set to the measured bass entry, so the 0.003 s error says the rule lands on the bass entry, not that it matches an ear to the millisecond. By ear they were noted at ~0:31, ~1:24 and ~2:20.
- Missed: ~3:04, an effect heard as a drop with no bass entry. An energy and bass rule cannot see it.
- Extra: 0:52.9, a return after a short pause, not a drop.
- One track is not enough to tune on; the rule is unchanged except for the two fixes in the commit. Two more tracks are still to come (S6).

---

## S1 – `fp-person-det` 0.1.0: `yolo11n` fine-tuned on VisDrone person (12 Dec 2026)

**Setup**
- Training: `yolo11n.pt` (COCO) fine-tuned on VisDrone2019-DET **train** (6,471 images), one class `person` = `pedestrian` + `people`, ignored regions greyed out (`ml/scripts/build_visdrone_person.py`). imgsz 640, 40 epochs, batch 16, Ultralytics 8.4.234 defaults (AdamW lr 0.002 chosen by `optimizer=auto`, mosaic off for the last 10 epochs), seed 0. 1.55 h on Google Colab, one T4.
- Weights evaluated: **`last.pt`** (epoch 40), not `best.pt`: `best.pt` is picked on the same val split we report on. Here both are the same epoch's numbers (Ultralytics mAP50 0.493 at epochs 38–40).
- Evaluation: same code and rules as G0 (ignored regions honoured, IoU 0.5, AP50 over all confidences, recall and precision at 0.25), on VisDrone2019-DET **val**, 548 images. Ultralytics' own val reports mAP50 0.493 at 640; ours is 0.502, the difference being ignored regions and the person mapping.
- Hardware for `inference ms`: Colab T4, median forward pass at batch 1. G0 was measured on a Kaggle T4, so ms between the two tables differ by runtime as well as by model.
- Code: `ml/notebooks/finetune_visdrone_colab.ipynb` and `ml/scripts/g0_visdrone.py`, commit `326a6fa`. Weights: release `fp-person-det-0.1.0`, sha256 `cafd18dd…53bd` (`ml/models/fp-person-det/0.1.0/card.yaml`).

| imgsz | lighting | images | people | recall@0.25 | precision@0.25 | AP50 | AP50 G0 | GFLOPs | inference ms (T4) |
|---:|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| 640 | all | 548 | 13,969 | 0.458 | 0.683 | **0.502** | 0.168 | 6.6 | 7.8 |
| 640 | day | 536 | 13,395 | 0.454 | 0.684 | 0.500 | 0.166 | 6.6 | 7.8 |
| 640 | night | 12 | 574 | 0.549 | 0.660 | 0.557 | 0.210 | 6.6 | 7.8 |
| 1280 | all | 548 | 13,969 | 0.597 | 0.734 | **0.658** | 0.385 | 27.0 | 8.3 |
| 1280 | day | 536 | 13,395 | 0.593 | 0.736 | 0.657 | 0.381 | 27.0 | 8.3 |
| 1280 | night | 12 | 574 | 0.688 | 0.694 | 0.704 | 0.497 | 27.0 | 8.3 |

**Reading**
- Fine-tuning triples AP50 at 640 (0.168 → 0.502) and recall goes from about 1 in 15 people to about 1 in 2. Precision drops (0.815 → 0.683): the model now commits to small, uncertain people the pretrained one ignored.
- The same 640-trained weights run at 1280 reach 0.658, above both the G0 1280 baseline (0.385) and themselves at 640, for 4× the GFLOPs. Small people still limit 640; a model trained at 1280 (0.2.0) is the next run for drone sensors (DD §10.4).
- Night rows still rest on 12 images: **not conclusive**.
- Validation curve: AP50 was still rising slowly at epoch 40 (0.476 at 30, 0.493 at 40, Ultralytics val), so more epochs could add a little; not tried.
- **Numbers to beat at G2** (sim + VisDrone must beat VisDrone-only and be no worse on VisDrone val): AP50 **0.502 at 640**, **0.658 at 1280** on VisDrone val, person only.
