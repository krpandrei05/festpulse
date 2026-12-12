# FestPulse – Phase Plan
 
Updated 12 Dec 2026 (Phase 3). This file says **only** which phase comes next, who does it, where the work happens, which skill or tool is used, and when to start a new session. All product decisions are in `docs/design-decisions.md`.
 
**First step in every new session:** read `docs/design-decisions.md`, then the current phase in this file.
 
Abbreviations:
- **A** = Andrei (everything that is not ML);
- **S** = Solomon, the teammate (ML);
- **CC** = local Claude Code, from the desktop app (Code tab) or the terminal;
- **Chat** = regular Claude.
 
---
 
## Where the work happens
- **The GitHub repo is the source of truth for both of us.** Pro and Max plans cannot share Claude projects, so design docs, ADRs, tickets and code live in the repo. Each person uses their own Claude on the same repo.
- **Local Claude Code (CC)** is used for everything that writes files to the repo: decisions, architecture, tickets, code. The mattpocock skills are built for a repo. For A it must be local, not cloud, because MCP for Unity connects to the Unity editor on the laptop.
- **Chat** is used for quick questions, web searches and the pitch.
- **The teammate** writes ML code with CC on his laptop and runs it on Colab or Kaggle (the notebook pulls the code from the repo).
 
## Working rules
- **New session for every phase.** At the end, run **mattpocock-skills:handoff** and save the result to **your own** handoff file: `docs/handoff-a.md` (A) or `docs/handoff-s.md` (S). Never write the other person's file: both tracks run in parallel, and one shared file would be overwritten. In a joint phase (A + S), the person at the keyboard writes their own file and tells the other. At the start of a session, read your own handoff, plus the other person's when your work depends on theirs.
- **Model:** Opus for the decisions in phases 0, 1 and 3 and for hard bugs; Sonnet for implementation in phases 4–8.
- **Usage:**
  - precise requests;
  - no subagents and no deep research;
  - only one MCP: MCP for Unity, only for A;
  - if usage drains fast, run **explain-usage**.
- **Small, frequent commits;** `git pull` before every session.
- **Language:** talk to Claude in Romanian; all documents, code, comments and commits are in English.
- **Ownership:** S works in `ml/`, A in `sim/`, `services/`, `apps/`. Changes to `docs/` are announced to the other person first. Each works on their own branch (`ml/...`, `sim/...`) and merges to `main` when a piece works.
 
---
 
## Phase −1 – Minimal repo · A · 15 min · CC
- Create the `festpulse` repo on GitHub and invite the teammate.
- Put `design-decisions.md` and `plan.md` in `docs/`.
- Run **mattpocock-skills:setup-matt-pocock-skills** once (ticket tracker and doc layout).
 
## Phase 0 – Close open decisions · A + S · ~1 h · CC
- **Skill:** **mattpocock-skills:grill-with-docs**
- **Input:** section 12 ("Still open") of `docs/design-decisions.md`.
- **Output in the repo:** the updated decisions doc, plus ADRs and the glossary.
- **Done when:** section 12 is empty or holds only consciously deferred items.
 
## Phase 1 – Architecture and contracts · A + S · ~1.5 h · CC
- **Skill:** **engineering:system-design**
- **Output:** `docs/architecture.md`, with:
  - the components (simulator, edge, central, stage context, orchestrator, apps);
  - **MQTT topics and schemas;**
  - the training-data format exported by the simulator;
  - the Python interfaces between the ML modules (S) and the services (A).
- **Done when:** A and S can work separately without blocking each other.
 
## Phase 2 – Setup · A and S in parallel · ~1 h · CC
- **A:**
  - `CLAUDE.md`, written with **mattpocock-skills:writing-for-agents** (at most 20 lines, pointing to `docs/`, and including the language and ownership rules above);
  - Unity 6 LTS;
  - **MCP for Unity** (open-source, CoplayDev), connected to Claude Code.
- **S:** Claude Code on his laptop; Colab or Kaggle connected to the repo; Ultralytics; an evaluation notebook; ML gate G0 (below).
 
## Phase 3 – Tickets · A + S · ~45 min · CC
- **Skill:** **mattpocock-skills:to-tickets**
- **Ask explicitly for:**
  - two parallel tracks, one for A and one for S;
  - each track's first ticket is a vertical slice;
  - cross-track dependencies marked, e.g. "S needs the data export from A".
 
## Phase 4 – Parallel tracks · Friday evening → Saturday · CC
**A – Simulator**
- **Order:**
  1. the world, minimal (beach, one stage, fences);
  2. a small crowd;
  3. cameras and drones;
  4. **data export v0:** still episodes, day, `bounds` boxes, 1–2 zones, RGB only; the same code renders the G1 realism frames, and its first output becomes `contracts/dataset-sample/`;
  5. **the fallen-person scenario + data export v1** (clip episodes with that event): the demo's core and the only source for S's temporal fallen-person model;
  6. night and lights, then the music timeline and the drop;
  7. the moshpit (normal and incident) and fight scenarios + **data export v2** with every event type (instance masks if time allows).
  Decided in Phase 3: S already trains on VisDrone for daytime detection, so the simulator's value is `person_down`, festival night and temporal events, and those exports must not wait until last.
- **Skills and tools:**
  - **mattpocock-skills:prototype** for the large-crowd test (GPU animation);
  - **mattpocock-skills:implement** for each ticket;
  - MCP for Unity for assembling scenes.
 
**S – ML** (code written in CC, training on Colab or Kaggle)
- **Order:**
  1. person detection (day, night, thermal, from above);
  2. fallen person;
  3. fight, and normal moshpit vs. moshpit with an incident;
  4. evaluation on unseen scenarios and on VisDrone;
  5. comparison with the simple rules.
- **Skills:**
  - **mattpocock-skills:implement;**
  - **mattpocock-skills:tdd** for evaluation and metrics code.
 
## ML quality gates · S (A renders for G1) · CC
Each gate has a check and a fallback, so the demo never depends on a model turning out well. Results go to `docs/results.md`.

| Gate | When | Check | If it fails |
|---|---|---|---|
| G0 Baseline | Phase 2, no simulator needed | pretrained `yolo11n` on VisDrone (day and night) and DroneCrowd: recall, mAP50, counting error | nothing: it is the number to beat |
| G1 Realism | as soon as the simulator renders people | recall of pretrained `yolo11n` on simulator frames; drone frames at 50, 70 and 120 m at 640, 1280 and 2×2 tiling (`docs/architecture.md` section 19, point 7). Since G0, its main job is to check that the simulator behaves like VisDrone (similar recall at the same person size in pixels) | change characters and randomization (decisions section 4); confirm or change the drone input size |
| G2 Detector | 6 h after `fp-synth-v1` reaches S | the detector trained on simulator + VisDrone beats the one fine-tuned **on VisDrone only** on held-out simulator episodes (`person_down`, night), and is no worse on VisDrone val. The VisDrone-only model is the baseline because it shows what the simulator adds | the demo uses the VisDrone-only fine-tuned detector (person only), or pretrained `yolo11n` if that is not ready; fallen person uses its rule |
| G3 Temporal models | a fixed time at least 4 h before Phase 7, set once the submission time is known (moved in Phase 3: the original Sat 12 Dec, 18:00 came before the tickets) | each model (fallen person, fight, moshpit) beats its rule twin on unseen scenarios; main metric: false alarms per hour on normal moshpits | the demo uses the rule and says so |
| G4 Real chain | Phase 7 | models on recorded edge tracks, not ground-truth labels: false alarms per hour, time to detect | tune thresholds, or fall back to the rule |
 
## Phase 5 – Services · A · Saturday · CC
- **Scope:**
  - the edge (wraps S's modules);
  - the central system (source fusion, confirmation, priorities);
  - stage context (audio + timecode, rule first);
  - the drone orchestrator (patrol, missions, battery, preventive positioning);
  - the incident flow and the audit log.
- **Skills:** **mattpocock-skills:implement;** **mattpocock-skills:tdd** for pure logic (thresholds, routing, orchestration).
 
## Phase 5.5 – UI design before code · A · ~1.5 h · Chat
Done in Chat with the **Design System** and **Design** artifact types, not in code. Can run while S is training.
1. **Design System** first: dark "night operations" theme, type scale, spacing, and colors reserved for the three alert levels (critical / attention / info), checked for contrast.
2. **Design** canvas: mockups per screen. FestPulse Control (world view, camera view, stage panel, drone fleet, incident timeline) and FestPulse Field per role (medic, security, steward, pilot, stage manager). Ask for 2–3 directions, pick one, iterate.
3. Field-app rules to give the design: readable at night and in sunlight, large tap targets, one main action per screen, glanceable in 2 seconds, works alongside the radio.
4. Export the tokens and screen images into `docs/ui/` in the repo; Phase 6 implements them.
 
## Phase 6 – Apps · A · Saturday · CC
- **Input:** `docs/ui/` from Phase 5.5. Build with Unity UI Toolkit (USS styles, close to CSS), matching the tokens.
- **Scope:**
  - FestPulse Control (desktop): the Tesla-style world, camera views, alerts, the stage panel, the drone fleet;
  - FestPulse Field (Android): role-based login, pin, route, incident states.
- **Skills:**
  - **anthropic-skills:frontend-design** for the visual direction;
  - **dataviz** for the heat map, charts and indicators;
  - **mattpocock-skills:implement.**
 
## Phase 7 – End-to-end integration · A + S · Saturday evening · CC
- **Goal:** the demo script from section 11 of the decisions doc runs fully, on two laptops.
- **Skill:** **mattpocock-skills:diagnosing-bugs.**
 
## Phase 8 – Numbers and hardening · A + S · overnight · CC
- **S:** the real numbers (detection, fallen person, moshpit, false alarms per hour, localization error), saved to `docs/results.md`. We do not invent numbers.
- **A:**
  - **mattpocock-skills:code-review** on whatever could break in the demo;
  - offline mode;
  - one-command startup;
  - **a backup video recording.**
 
## Phase 9 – Pitch and rehearsals · A + S · Sunday morning · Chat
- **Skill:** **startup:startup-pitch** (the 2–3 minute version + Q&A). Make the slides in Chat too.
- **Input:** upload `docs/design-decisions.md` and `docs/results.md` to the chat.
- At least 3 timed rehearsals.
 
---
 
| Phase | Who | Where | Skill / tool |
|---|---|---|---|
| −1. Minimal repo | A | CC | setup-matt-pocock-skills |
| 0. Open decisions | A+S | CC | grill-with-docs |
| 1. Architecture | A+S | CC | system-design |
| 2. Setup | A, S | CC | writing-for-agents, MCP for Unity |
| 3. Tickets | A+S | CC | to-tickets |
| 4A. Simulator | A | CC | prototype, implement, MCP for Unity |
| 4S. ML | S | CC + Colab/Kaggle | implement, tdd |
| 5. Services | A | CC | implement, tdd |
| 5.5. UI design | A | Chat | Design System + Design types |
| 6. Apps | A | CC | frontend-design, dataviz, implement |
| 7. Integration | A+S | CC | diagnosing-bugs |
| 8. Numbers + hardening | A+S | CC | code-review |
| 9. Pitch | A+S | Chat | startup-pitch |
 