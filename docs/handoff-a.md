# Handoff (A): after the 20:00 pre-judging — re-plan, then make the crowd, the scenarios and the drones real

A's handoff file. S keeps his own in `docs/handoff-s.md`. Never write S's file.

Written Saturday 12 Dec 2026, about 21:50, by the session that built the demo world (Andrei, A, at the keyboard). This change is **not committed**: tell S first.

## State

- `main` = `sim/a12-demo-world` = `2c97fbd`, pushed. Delivery and limits: comments on #8 and #17 (both open).
- Untracked in the repo root: `FestPulse-prejurizare.pptx` (not from this session; do not commit without asking).
- Run order and keys: `docs/demo-runbook.md`. Server: `ml\.venv\Scripts\python ml/demo/server.py --live sim\Recordings\live\episodes\ep-live --site sim/demo/site_festival.yaml`.

## What works and what does not (seen live on the control screen)

| Item | State |
|---|---|
| Fall (F) + scripted ambulance | works; the ambulance leaves by itself 6 s after the fall, not on Confirm |
| Normal moshpit (M) | detected, intermittently; 12 runners in a neat ring, which looks like a round dance |
| Fight (B) | **not detected**: the tracks of three lunging people break; with `--source labels` also no incident |
| Fall inside the pit | **not detected**: lying diagonally it is boxed as upright or weakly, turned across the image not at all |
| Presenter camera (keys 1–8, WASD) | works |

- A moving drone camera raised 4 false fights in 108 s; `drone-t2` images are recorded only while it hovers.
- About 600 people inside a drone view broke the pit detection.
- `cam-foh-1` raised false pits (65 of 71 ticks) and is out of the live recording.
- The unfinished pit-fall code is in the session's notes folder as `pit-fall-wip.patch` (not in git).

## What Andrei asked for next (new requirements)

1. **A dense crowd that reads as a festival**, with a target density.
2. **A real moshpit** (chaotic motion, collisions), not a ring.
3. **A real fight**, not a dance of punches.
4. **Three patrol drones by zone**, plus fixed cameras/tethered drones sized to the crowd, with event validation between sources.
5. Work in planned phases, ticket by ticket, deciding before coding.

The Unity data is what S trains on: variety and believable motion matter most.

## Proposed sizing (estimates from geometry, not measured: verify before building)

Areas from `config/site.yaml`: `main-golden` 4,135 m² (about 3,700 usable), `main-front` 15,500 m².

**Crowd:** about 4,000 animated people in the Golden Circle (about 2.5/m² on the front 1,200 m², 0.4/m² behind), optionally about 2,000 cheap static ones in `main-front`. Fallback if the laptop cannot: about 1,500. Needs GPU animation (#19); 666 is what runs today. A critical-density moment needs a patch of about 200 m² at 4.5/m².

**Cameras:** 50 m altitude with a narrow lens (vertical field of view 25°, pitch -65°) covers about 43 × 27 m (1,150 m²) with a standing person about 35 px tall at 1280 × 720. This keeps the 50–70 m of DD §5 (25 m with 50° gives the same picture).

| Cameras | Count | Covers | fps |
|---|---|---|---|
| Patrol drones (stop and look at waypoints, never analyse while moving) | 3 | P1 Golden Circle west, P2 Golden Circle east, P3 front strip of `main-front` | 5 |
| Tethered drones / fixed, always watching | 4 | the Golden Circle, continuously | 2, 5 near an incident |
| High overview (density only) | 1 | `main-front` | 1 |

About 24 frames/s in all, inside the 30 of DD §4. The patrol drone is the second source for two-source confirmation (#14).

## Tickets: extend the existing ones (drafts, not posted)

- **#19** (throwaway prototype): answer with 4,000 and 1,500 people, fps with all cameras rendering, and detector recall on a dense frame.
- **New ticket:** put the dense crowd into the real scene, after #19. Done when the chosen count runs at the chosen fps and the fall still raises one incident.
- **#17:** define the moshpit (chaotic, collisions, people fall and get up) and the fight (contact, someone falls, bystanders back off) with S, because `cyclic-motion@1` expects circular or radial motion. Done when each is detected in at least 4 of 5 runs with no false alarm in 10 minutes of calm crowd (proposed figures).
- **#18:** three patrol drones with the zones above, stop-and-look.
- **#14 / #9:** already cover two-source confirmation, persistence and the audit log. Drones do not talk to each other in the design: they report to central. Direct drone-to-drone links would need an ADR.

## Order

1. A + S, 30–45 min: the pre-judging feedback, DD §11, every open ticket as must / if time / cut; set the G3 time.
2. #19, then the dense crowd, then the camera layout (the export uses these poses).
3. #17 realism and detection, with S. The wave 2 design (fight, chaotic and circle pits, incident pits; dataset only) is in `docs/wave2-fight-moshpit.md`: build it after wave 1's export ends. Put today's failures into the data: lying people in every orientation, among runners, dark clothes.
4. Export: build the tool early (#7, #8), send S a small sample first, run at scale after 2 and 3. Keep some scenarios out of training.

## Open questions for Andrei

- When is the final submission, and what did the pre-jury say? It decides what gets cut.

## To tell S

`drone-t2-rgb` is new in `config/sensors.yaml` (the camera count in `contracts/` changed with it); the demo site file is `sim/demo/site_festival.yaml`; `docs/demo-runbook.md` changed; this handoff; `docs/wave2-fight-moshpit.md` (new) and its line in DD §8, with the new event fields to agree (`style`, `falls`, the normal → incident split).

## Pitfalls

- **Never `git switch main` while Unity is open on `sim/`.** `git merge origin/main` on the `sim/...` branch, then `git push origin sim/<branch>:main` and `git branch -f main origin/main`. S pushes to `main` often: fetch right before pushing.
- **UnityMCP** (`http://127.0.0.1:8090/mcp`) drops when the editor restarts or closes; Andrei starts it from Window > MCP for Unity. It was disconnected at the end of the demo.
- Unity now runs on the RTX 4070 (about 0.9x real time with 666 people). `ml\.venv` has CUDA torch and the detector picks the GPU; do not reinstall a CPU build over it.
- After a change to the site builder run **FestPulse > Build Site** (the scene is git-ignored). Code changes during Play recompile and break the run: stop first.
- `execute_code` compiles C# 6 and blocks `AssetDatabase.DeleteAsset`.
- Mixamo `.fbx` files (`sim/Assets/ThirdParty/Mixamo/`) stay out of git; downloads need Andrei to confirm the save dialog. After a fresh clone run `python sim/tools/fetch_rocketbox.py` first.
- No light casts shadows (long day shadows were detected as lying people). The night look: half dark, no big floodlights.
- `sim/Assets/Tests/EditMode/FrameLabelerTests (1).cs~` is an old untracked duplicate; delete only if Andrei says so.

## How the user likes to work

- Talk in Romanian; every file, comment and commit in English. The teammate is S (Solomon, also called Stefan).
- A stage crowd mostly dances in place (about 70% dancing, 20% standing, 10% walking at the back); the ground is bare earth.
- Commit and push only when asked. `docs/` changes are announced to S before committing.

## Suggested skills

- `mattpocock-skills:grilling`: settle the sizing and what counts as a real moshpit and fight before coding.
- `mattpocock-skills:prototype`: #19.
- `mattpocock-skills:diagnosing-bugs`: the fight and pit-fall detection, on the recorded runs in `sim/Recordings/`.
- `mattpocock-skills:tdd`: pure logic (#14, #18).
