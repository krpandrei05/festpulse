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
