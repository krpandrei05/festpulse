# Handoff – S (ML)

Last updated 12 Dec 2026 (Phase 4, track S). Read with `docs/plan.md` (current phase) and `docs/results.md`.

## Done and on `main`

| Ticket | What | Where |
|:---|:---|:---|
| #4 [S1] | `fp-person-det` 0.1.0: yolo11n fine-tuned on VisDrone person, 640, 40 epochs, `last.pt`. AP50 0.502 at 640, 0.658 at 1280 (G0: 0.168 / 0.385). Release `fp-person-det-0.1.0`, sha256 in the card. | `ml/models/fp-person-det/0.1.0/card.yaml`, `ml/scripts/fetch_weights.py`, `ml/notebooks/finetune_visdrone_colab.ipynb`, results.md S1 |
| #11 [S3] | §11 dataset loaders: `SynthDataset`, YOLO export (`person`, `person_down`), label windows with edge-like noise. | `ml/festpulse_ml/data/synth*.py`, `ml/scripts/build_synth_yolo.py` |
| #12 [S4] | Rule twins `lying-persistence@1`, `asym-motion@1`, `cyclic-motion@1`, registry `name@version`; < 50 ms per window on CPU. | `ml/festpulse_ml/rules/`, `ml/festpulse_ml/registry.py` |
| #6 [S6] | Audio cue rule `audio-energy-onsets@1`, one CC-BY track with rule and hand cue files, rule-vs-hand gap. | `ml/festpulse_ml/rules/audio_energy_onsets.py`, `ml/scripts/cues.py`, `config/cues/`, results.md S6 |
| #22 [S5] | Evaluation harness: analyzer vs. rule twin, alarms counted as the central raises them (§6.4, flow.py), recall / precision / time to detect / false alarms per hour on normal moshpits. | `ml/festpulse_ml/eval/analyzers.py`, `ml/scripts/eval_analyzers.py` |
| #13 [A8] | Andrei's `intrusion-polygon@1` and `density-threshold@1`, reviewed by S: PR #28 approved and merged (`b9ec39b`, fixes in `e19c70f`: critical candidates on the critical cells, `areas` required, turbulence only from dense cells held 3 s). Not done, not blocking: review points d–g (sway-tolerant 10 s clock, gap boundary test, boundary tests, named level constants). | `ml/festpulse_ml/rules/` |

## Perception bridge and in-process runner (prototype, 12 Dec 2026 afternoon)

- G1 on the sample (results.md G1): fp-person-det 0.1.0 sees Unity's people (97% fixed at 640, 98% drone at 1280); COCO pose sees almost nobody at these sizes, so no keypoints.
- `festpulse_ml/perception/`: image -> detector -> ByteTrack -> person_down from box shape (`PostureRule`, thresholds configurable) -> ground point + sigma -> `FrameObs`. Blind spot: a body lying along a fixed camera's line of sight is not marked down; the demo fall must be across the view.
- `ml/scripts/run_pipeline.py`: episode (replay from images or labels, or `--live` folder) -> bridge -> SensorWindows -> rule twins in Andrei's `AnalyzerHost` -> `IncidentFlow`, in one process, `services/central` used read-only as a library. Prints incidents and alerts; `--audit` writes the audit log. A synthetic fall at t = 4 s is raised at t = 10.5 s.

### Questions for Andrei (runner, before 20:00)

1. **Live frame format.** `--live` follows a §11 episode folder as it is written (labels.jsonl lines appended, each frame JPG written before its line). Can the simulator export that way while playing, or will frames only come over MQTT (§7.4 envelope)? If MQTT: which topic, and does each frame carry `ts`, intrinsics and pose? Then the runner gets an MQTT frame source.
2. **Where perception runs.** Is the plan that `services/edge` wraps `festpulse_ml.perception.bridge.Perception`, one per sensor and one sensor per process (Ultralytics' track-id counter is process-wide)? Local detector or the inference service for the demo?
3. **Output to the screen.** What does the Control app read for the 20:00 demo: central over MQTT (§7.6 topics), or would an `incidents.jsonl` / alerts feed written by the runner be enough as a stopgap?
4. **Moshpit activities.** `AnalyzerHost.run` keeps only `candidates`; `cyclic-motion@1`'s `ActivityOut` (normal / incident moshpit) is dropped. Where should activities go (topic, field), and should a moshpit in state `incident` become a candidate?
5. **Site and zones.** No `config/site.yaml` yet (#3); the runner builds a one-zone site from `episode.zone`, and every track goes to that zone (no footprint split).
6. **Fall scenario (#8).** The body must fall across the fixed camera's view (box-shape rule), stay down at least 5 s (lying-persistence) and be in an image frame often enough: `image_every` 2 (5 fps at 10 fps labels) rather than the default 5 for the demo cameras.
7. **Commands.** Answered by S: the operator confirms, the runner never does (`ml/demo/` sends control commands).
8. **Control screen location.** `ml/demo/` (server + page, `ml/demo/README.md`) is a stopgap Control screen; S asked to move it to `apps/control/`. Until Andrei agrees it stays in `ml/demo/`.
9. **density-threshold@1 near a normal moshpit** (S's check, 12 Dec, ground-level simulation with the runner's ground map, `ml/tests/test_ground_map.py`): a circle or push pit in a crowd at 4.5-5/m² is never critical; the turbulence path never fired, even with neighbouring edge cells pushed in opposite directions. What does fire: the *sustained* path, when the pit's edge is at 5.5-6/m² for 10 s (pit pushes the front rows together). Proposal, not implemented (A's rule): within the radius + 2 m of a moshpit that cyclic-motion reports as `normal`, sustained density alone gives `attention` (level 2) with `evidence.near_normal_moshpit = 1`; it goes critical if the pit turns `incident`, if the density passes 6/m², or after 30 s. Turbulence and everything away from the pit stay as they are. Location-bound, not stage-bound (a drop alone never lowers a level, DD §9.3). Needs activities to reach zone analyzers (question 4).

### Decisions for the 12 Dec evening demo (S, 12 Dec 2026, 16:30)

Taken by S while questions 1, 3, 4 and 8 wait for Andrei; they hold until 20:00 unless he objects.
- **Live frames through a folder** (question 1): Unity writes a §11 episode folder while playing (each frame JPG first, then its `labels.jsonl` line, flushed), and `run_pipeline.py --live` / `ml/demo/server.py --live` follow it. No MQTT frame source tonight.
- **The screen stays `ml/demo/`** (questions 3 and 8): the runner feeds it in-process over its websocket; no `incidents.jsonl` feed and no move to `apps/control/` tonight.
- **Activities go straight to the screen** (question 4): the demo server runs `cyclic-motion@1` directly for the moshpit state, beside central's `AnalyzerHost`; central does not forward activities yet.
- **MQTT (#9 [A6], the MQTT part of #14 [A9]) and `apps/` (#20 [A15], #21 [A16]) come after 20:00.** The 20:00 chain is Unity live folder -> perception bridge -> rule twins -> `IncidentFlow` (in-process) -> `ml/demo/`.
- How to run it on Andrei's laptop: `ml/demo/README.md`.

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

## Open, not started

- #5 [S2] G0 finish: VisDrone test-dev night sample (val has only 12 night images), DroneCrowd counting error.
- #23 [S7] crowd counter.
