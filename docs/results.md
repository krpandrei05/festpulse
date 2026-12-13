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

---

## G1 – Detectors on Unity frames: `contracts/dataset-sample` (12 Dec 2026)

**Setup**
- Data: the simulator's sample episode `ep-0001` (#1 [A1]): day, bare-earth field, 30 upright people spread out in front of one stage, 20 images per camera. **c0** fixed camera at 10 m, people 27–67 px tall (median 36); **c1** drone at 65 m pitched 60°, people 7–12 px tall (median 9). Same 30 people in every frame, so the 600 person-instances per camera are strongly correlated: **one easy scene, not a benchmark**.
- Labels: the simulator's boxes (`bbox_source: bounds`, renderer bounds, a little looser than a tight box). Metrics as in G0 (IoU 0.5, recall and precision at confidence 0.25, AP50 over all confidences); IoU 0.3 also shown because a few pixels of box slack matter at 9 px.
- Models: `yolo11n` (COCO, the G1 reference), `fp-person-det` 0.1.0 (S1), `yolo11n-pose` (COCO). Pose PCK@0.2: of label-visible keypoints of the people found, the share within 0.2 × box height.
- Timing: **CPU of S's laptop** (AMD Ryzen 5 5500U, 6 torch threads), per image, pre-processing + forward pass + NMS, median over 19 images. Not a GPU or Jetson figure.
- Code: `ml/scripts/g1_sample.py`, commit `426bc71`; rows in `ml/results/g1/g1-dataset-sample.jsonl`.

| camera | model | imgsz | recall@0.25 | precision@0.25 | AP50 | AP (IoU 0.3) | CPU ms / image |
|:---|:---|---:|---:|---:|---:|---:|---:|
| c0 fixed, 36 px | yolo11n | 640 | 0.128 | 0.963 | 0.778 | 0.867 | 36 |
| c0 fixed, 36 px | yolo11n | 1280 | 0.905 | 0.982 | 0.983 | 0.991 | 94 |
| c0 fixed, 36 px | **fp-person-det 0.1.0** | **640** | **0.968** | 0.895 | **0.974** | 0.994 | **33** |
| c0 fixed, 36 px | fp-person-det 0.1.0 | 1280 | 0.977 | 0.939 | 0.992 | 0.998 | 91 |
| c0 fixed, 36 px | yolo11n-pose | 640 | 0.000 | – | 0.000 | 0.000 | 37 |
| c0 fixed, 36 px | yolo11n-pose | 1280 | 0.018 | 1.000 | 0.088 | 0.088 | 100 |
| c1 drone, 9 px | yolo11n | 640 | 0.000 | – | 0.000 | 0.000 | 30 |
| c1 drone, 9 px | yolo11n | 1280 | 0.000 | – | 0.000 | 0.000 | 95 |
| c1 drone, 9 px | fp-person-det 0.1.0 | 640 | 0.295 | 0.420 | 0.182 | 0.785 | 30 |
| c1 drone, 9 px | **fp-person-det 0.1.0** | **1280** | **0.980** | 0.925 | **0.986** | 0.997 | **98** |
| c1 drone, 9 px | yolo11n-pose | 640 / 1280 | 0.000 | – | 0.000 | 0.000 | 33 / 106 |

Captures (`fp-person-det` 0.1.0; green = label, red = detection at conf ≥ 0.25): `ml/results/g1/g1-ep-0001-c0-fixed-640.jpg`, `ml/results/g1/g1-ep-0001-c1-drone-1280.jpg` (crowd crop, 3× zoom).

**Reading**
- The VisDrone fine-tune sees Unity's people: recall 0.97 on the fixed camera at 640 and 0.98 from the drone at 1280. The COCO model sees none of them from the drone and only 1 in 8 at 640 on the fixed camera (at 1280: 0.91). So the simulator's people are not too easy for a COCO model; the gain comes from VisDrone's small, top-down people.
- From the drone, 640 is not enough (recall 0.30); 1280 is needed at 65 m. This supports DD §10.4's provisional 1280 for drones, on one scene only.
- `yolo11n-pose` (COCO) finds almost nobody at these sizes: 0 at 640 on 36 px people, 2% at 1280 (where found, 72% of keypoints within 0.2 × height). **Keypoints are not available from these cameras** with a stock pose model; the rule twins already work without keypoints (architecture §12), and `person_down` must come from the detector (fp-synth, S8), not from pose.
- These numbers are higher than on VisDrone val (0.502 / 0.658) because the scene is easy: spread-out people, no occlusion, a plain earth background, daylight. They show the simulator's people are detectable, not how the detector does in a dense night crowd. G1 proper needs frames at 50, 70 and 120 m, a dense crowd and night (#7 [A4], #15 [A10]).
- CPU on S's laptop: about 33 ms per frame at 640 and 95 ms at 1280, i.e. ~30 and ~10 frames per second in total. At 5 fps per camera that is about six fixed cameras at 640, or two drone streams at 1280, if nothing else runs on the CPU.

## S-holes – `hole-events@1`: moshpits from holes in the crowd, fp-synth-v3 (13 Dec 2026)

- Rule: `ml/festpulse_ml/rules/holes.py` (black top-hat on a 1 m ground density map built from one image's detections). A normal pit is a round hole 3–12 m across whose ring is ≥ 1.3× denser than the image's typical crowd, with crowd 2 m further out, that has existed ≥ 3 s within ±2 m. Fights and the "someone stays put inside the pit" incident proxy are in the code but off (both gave many false outputs).
- Data: fp-synth-v3, both drones per clip (images every 1–2 s); detections from S1's G2 cache `~/festpulse-cache/v3-g2` (`-raw` files at conf ≥ 0.3). Tuned on the `tuning` half of `~/festpulse-cache/v3-split.yaml`; one run on `verification`.
- Scorer: `ml/scripts/holes_eval.py`; details, tuning steps and the pre-split label look in `ml/reports/hole-events-v3.md`.

| Part | Episodes | Images | Normal pits caught | Incident pits caught | False outputs | False / image |
|:---|---:|---:|---:|---:|---:|---:|
| Tuning, persistence 2 images | 28 of 31 | 744 | 10 / 17 | 0 / 7 | 6 | 0.008 |
| **Verification, persistence 2 images (one run)** | 29 | 812 | **11 / 16** | **0 / 5** | **29** | **0.036** |
| Tuning, persistence ≥ 3 s (merged version) | 28 of 31 | 744 | 9 / 17 | 0 / 7 | 4 | 0.005 |

**Reading**
- The verification run was made with persistence on 2 images; the merged version asks ≥ 3 s instead (same spot ± 2 m), checked on tuning only: one pit fewer, two false outputs fewer. Verification was not re-run.
- False outputs rose from 0.008 (tuning) to 0.036 per image (verification); 15 of the 29 come from the 3 crowd-only episodes, 9 of them in the densest one.
- **Incident pits: 0.** The G2 cache has no `person_down` box at all from these drones, so "a person_down inside the pit" never fires; the proxy without it gave 16–32 false incidents on normal pits.
- Before the split file existed, label statistics of some verification episodes were looked at (orders of magnitude only, before any threshold); see the report.
