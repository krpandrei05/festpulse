# Handoff (A): Phase 3 (Tickets) done → Phase 4 (parallel tracks)

A's handoff file. S keeps his own in `docs/handoff-s.md` (not created yet); until then this file is the latest for both.

Written 12 Dec 2026, at the end of the Phase 3 session (Andrei, A, at the keyboard). The next session is Phase 4 in `docs/plan.md`: A on the simulator track, Solomon (S) on the ML track, each from his own GitHub issues. Use Sonnet for implementation (`docs/plan.md`, working rules).

## State

- **Decisions of Phase 3** are in commit `c19e3cf` on `main` (pushed). Read the diff (`git show c19e3cf`) rather than a summary: `docs/architecture.md` §13 and §19 (closed, plus point 8), `docs/plan.md` (Phase 4A order, gates G1–G3), `docs/design-decisions.md` §8 and §10.4, `CLAUDE.md` (one ownership exception).
- **The teammate is now "S" (Solomon), not "T"**, in every doc. `ml/README.md` was renamed after that commit and is still uncommitted (see "Open").
- **Tickets:** 27 GitHub issues, https://github.com/krpandrei05/festpulse/issues/1 to /27. Titles carry the ticket key (`[A1]`…`[A16]`, `[S1]`…`[S11]`), and bodies refer to other tickets by key. Dependencies are native GitHub "blocked by" edges, plus a `Blocked by: #n` line in each body. Labels: `ready-for-human` (Unity GUI work, Kaggle runs) or `ready-for-agent` (Python with tests).
- **Where to start:**
  - A: #1 (A1, the simulator's vertical slice, ends in `contracts/dataset-sample/`) and #2 (A2, `fp_contracts`, agent-ready). Both unblock S (#11 S3, #12 S4).
  - S: #4 (S1, the ML vertical slice: finish the VisDrone fine-tune on branch `ml/visdrone-finetune`, package weights and card). #5 (S2) and #6 (S6) are unblocked too.
- S's Phase 2 is done in the repo: `ml/` package with tested eval code, G0 recorded in `docs/results.md` (still missing VisDrone test-dev and DroneCrowd, ticket S2). The fine-tune run's result was not known in this session.

## Decisions taken in this session, with reasons not written elsewhere

- **The `to-tickets` skill was not in the agent's skill list**, so its method was applied by hand (it was never tried with a slash command): two tracks, vertical first slices, cross-track dependencies written as "S needs … from A". The ticket generator was a throwaway script; the issues are the source of truth now.
- **Track prefix in titles instead of extra labels**, to keep the label set to the five triage labels (`docs/agents/triage-labels.md`). The four missing triage labels were created on GitHub in this session.
- **Docs were committed on `main` directly** (docs-only change), as the earlier handoff commit was.

## Open

- **Uncommitted:** `ml/README.md` (T → S, line 3) and this file. The user asked for the `ml/` rename although `ml/` is S's folder; tell S. S's branch `ml/visdrone-finetune` also edits `ml/README.md`, in a different hunk, so the merge should be clean.
- **S has not been told yet** about the `docs/` changes in `c19e3cf` (rule in `CLAUDE.md`): the new G2 baseline, his `cyclic-motion@1` rule twin, and A writing two rules in `ml/festpulse_ml/rules/` through a PR he reviews.
- **The G3 time is not fixed:** `docs/plan.md` says "at least 4 h before Phase 7"; set the hour once the submission time is known. G2 is relative (6 h after `fp-synth-v1` reaches S).
- **Drone input size** is 1280 provisionally (`docs/design-decisions.md` §10.4); final after ticket S8.
- **Skills missing from the agent's list may still be installed.** `to-tickets`, `implement` and `handoff` were not in the list, yet `/mattpocock-skills:handoff` loaded when the user typed it. To be sure a skill runs, type it with a slash (e.g. `/mattpocock-skills:implement #2`); naming it in the prompt works only for skills in the agent's list.

## Carried over from the Phase 2 handoff (still true)

- **MCP for Unity** is registered in Claude Code at local scope as `UnityMCP` → `http://127.0.0.1:8090/mcp` (port 8090, because 8080 is central's HTTP port, `docs/architecture.md` §14). If anyone presses Configure in the Unity window, check with `claude mcp get UnityMCP` that the URL is still 8090. The MCP server runs only while the Unity editor is open (Window → MCP for Unity; "Session Active (sim)" green), and Claude Code loads MCP tools at session start: **open Unity before starting a session that needs UnityMCP.** It was not connected during this session.
- `sim/` still holds HDRP template leftovers (`Assets/TutorialInfo/`, `Assets/Readme.asset`, `Assets/OutdoorsScene.unity`); ticket A1 replaces them.
- `apps/` (URP) does not exist yet. When it is created: copy the same MQTTnet DLL and check the first IL2CPP Android build (may need `link.xml`); see `docs/architecture.md` §2.
- MQTTnet against Mosquitto is unchecked (Docker Desktop was not running); first needed in ticket A6.
- The terminal `claude` CLI had an expired login; the desktop app works. `gh` is installed and logged in.
- Site sources for the world (ticket A3):
  - official 2026 festival map image: https://beachpleaseapp.b-cdn.net/site/camping/festival-map-2026.webp
  - NIBIRU interactive map: https://nibiru.net/en/map (its entities API returns 401 when called directly; coordinates were read from the page's own network responses in a browser)
  - OpenStreetMap venue outline: way 1366545872 (Overpass API)
- Laptop (A): 32 GB RAM, RTX 4070 Laptop (8 GB VRAM), Docker Desktop with the WSL2 backend (GPU in containers unchecked), plus an Ubuntu WSL2 distribution.

## How the user likes to work

- Talk in Romanian; every file and commit in English. Call the teammate S (Solomon), never T.
- Questions in numbered rounds with a recommendation after each; explain terms plainly and state proposed defaults explicitly.
- Verify facts on the web rather than from memory.
- Step-by-step guidance for GUI work, one checkpoint at a time, confirmed with screenshots.
- Commit and push only when asked. A's code goes on a `sim/...` branch and is fast-forwarded into `main` when it works. `docs/` changes are announced to S before committing.
- `git pull` (fast-forward) at the start of every session: S pushes to `main` too.

## Suggested skills

- `mattpocock-skills:prototype`: ticket A14 (large crowd with GPU animation).
- `mattpocock-skills:tdd`: pure logic in A2 (contract validation), A8 (rule twins), A9 and A13 (thresholds, routing, orchestration).
- `mattpocock-skills:codebase-design`: before laying out `services/` in A6, to keep edge, central and inference modules deep and testable.
- `mattpocock-skills:diagnosing-bugs`: when the end-to-end tracer (A6) misbehaves.
- `mattpocock-skills:domain-modeling`: if new terms appear (e.g. export versions, realism renders) that belong in `CONTEXT.md`.
- `mattpocock-skills:handoff`: at the end of Phase 4, saved to `docs/handoff-a.md` (S writes `docs/handoff-s.md`; see `docs/plan.md`, working rules).
