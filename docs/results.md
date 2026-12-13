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

## G2f – `fp-person-det` 0.2.0-g2f: VisDrone person + fp-synth-v1, two classes, 1280 (13 Dec 2026)

**Setup**
- Start: fp-person-det 0.1.0. Classes `person`, `person_down`. Trained at imgsz 1280, batch 8, for 1.25 h (Ultralytics `time=1.25`), val off during training, `close_mosaic=2`, Ultralytics 8.4.234, one Colab T4. Weights evaluated: `last.pt`.
- Train: VisDrone2019-DET train (person, as for 0.1.0) + fp-synth-v1 train, **crowd-checked**: every frame 000000 of fp-synth-v1 has no crowd drawn (all 150 stills, the first image of 38 of 40 clips; `ml/scripts/crowd_check.py`, `ml/results/fp-synth-v1-crowd-check.jsonl`), so those images keep only their people lying, or are left out. People under 30 % visible dropped elsewhere. fp-synth-v1 images: train 1,620, val 211, test 301.
- The first G2 run, on the unchecked set (thousands of labels on bare ground), was discarded.
- Evaluation: VisDrone2019-DET val with the G0 code (as S1); fp-synth-v1 **test** (never trained on; includes drones at 110–125 m, night only), crowd-checked like train, Ultralytics val at 1280 with `max_det=5000`, per class and as one class ("any person", `single_cls`).
- Code: `ml/notebooks/g2_synth_visdrone_colab.ipynb`, branch `ml/synth-v1` at `e52c41e`. Weights: `ml/models/fp-person-det/0.2.0-g2f/card.yaml` (not released).

| set | imgsz | class | AP50 G2f | AP50 0.1.0 |
|:---|---:|:---|---:|---:|
| VisDrone val | 1280 | person | 0.627 | **0.658** |
| VisDrone val | 640 | person | 0.402 | **0.502** |
| fp-synth-v1 test | 1280 | any person | **0.349** | 0.070 |
| fp-synth-v1 test | 1280 | person_down | **0.485** | – (no such class) |

**Reading**
- **G2f does not pass the bar set at S1** (no worse on VisDrone val): −0.031 at 1280 and −0.100 at 640. On real drone images it is a little weaker at 1280 and much weaker at 640.
- On Unity night frames it is far better: any person 0.070 → 0.349, and it now detects people lying directly (person_down 0.485), which 0.1.0 cannot.
- So G2f is not a replacement for 0.1.0 in general. It can serve the simulator demo at 1280 on every camera, where 640 is weak. Main stays on 0.1.0.
- fp-synth-v1 is night only, one scene, and its test shares that scene with train: the synthetic gain says nothing yet about a real festival.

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
