# Handoff – S (ML)

Last updated 12 Dec 2026 (Phase 4, track S). Read with `docs/plan.md` (current phase) and `docs/results.md`.

## Done and on `main`

| Ticket | What | Where |
|:---|:---|:---|
| #4 [S1] | `fp-person-det` 0.1.0: yolo11n fine-tuned on VisDrone person, 640, 40 epochs, `last.pt`. AP50 0.502 at 640, 0.658 at 1280 (G0: 0.168 / 0.385). Release `fp-person-det-0.1.0`, sha256 in the card. | `ml/models/fp-person-det/0.1.0/card.yaml`, `ml/scripts/fetch_weights.py`, `ml/notebooks/finetune_visdrone_colab.ipynb`, results.md S1 |
| #11 [S3] | Rule twins `lying-persistence@1`, `asym-motion@1`, `cyclic-motion@1`, registry `name@version`; < 50 ms per window on CPU. | `ml/festpulse_ml/rules/`, `ml/festpulse_ml/registry.py` |
| #12 [S4] | §11 dataset loaders: `SynthDataset`, YOLO export (`person`, `person_down`), label windows with edge-like noise. | `ml/festpulse_ml/data/synth*.py`, `ml/scripts/build_synth_yolo.py` |
| #6 [S6] | Audio cue rule `audio-energy-onsets@1`, one CC-BY track with rule and hand cue files, rule-vs-hand gap. | `ml/festpulse_ml/rules/audio_energy_onsets.py`, `ml/scripts/cues.py`, `config/cues/`, results.md S6 |
| #22 [S5] | Evaluation harness: analyzer vs. rule twin, alarms counted as the central raises them (§6.4, flow.py), recall / precision / time to detect / false alarms per hour on normal moshpits. | `ml/festpulse_ml/eval/analyzers.py`, `ml/scripts/eval_analyzers.py` |

## Notes on #6 [S6] audio cues (closed)

- One track only, by decision of S (12 Dec 2026): enough for the demo; the ticket's 2–3 tracks were reduced to one. Track `techno-festival` ("Techno Festival Vol. 2", Sascha Ende, CC BY 4.0). Rule finds 3 of 4 hand drops, 1 extra (results.md S6). The hand file checks drops only; build-ups and breakdowns are the rule's, unchecked.
- Audio lives in `~/Music/festpulse/`, not in git; list, licence and sha256 in `config/cues/tracks.yaml`, credits in `ml/README.md`. The audio file for the sim goes to Andrei (`sim/Assets/Audio/`, his folder).
- To tell Andrei (A11 #16 was waiting on it): cue file format (`festpulse_ml/cues.py`, schema 1) and that `config/cues/<track_id>.json` is the hand file stagectx should read.

## Decisions taken this session

- **Next Colab training is G2 (sim + VisDrone), not 0.2.0.** The 1280-trained `fp-person-det` 0.2.0 for drones is not started; it waits until Andrei's simulator images arrive (#7 [A4] export at scale), then G2 (#24 [S8]) trains sim + VisDrone and must beat 0.502 at 640 / 0.658 at 1280 on VisDrone val. Decide then whether that run is at 1280.
- Evaluate `last.pt`, never `best.pt` (best is picked on the reported val split). Never use Ultralytics `time=`: it overrides `epochs`.
- Window noise for label windows: per-track ground bias 0.5 m + per-frame jitter 0.1 m. With jitter ≥ 0.15 m `asym-motion@1` sees fights in a calm crowd (sweep in the S4 commit); known limit, not tuned.
- Commercial tracks are not used (DD §9); CC-BY only.

## Waiting on Andrei

- #8 [A5] fallen-person clips and #17 [A12] fight / moshpit episodes: needed before the harness gives G3 numbers (#25 [S9], #26 [S10]).
- #7 [A4] fp-synth at scale: needed for G2 (#24 [S8]).
- #13 [A8] PR #28 (intrusion-polygon, density-threshold): my review asked for changes (critical location, `areas=` no-op, turbulence false positives, tests).

## Open, not started

- #5 [S2] G0 finish: VisDrone test-dev night sample (val has only 12 night images), DroneCrowd counting error.
- #23 [S7] crowd counter.
