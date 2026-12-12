# Handoff (A): Phase 4, #2 [A2] and #1 [A1] done → #3 [A3] next

A's handoff file. S keeps his own in `docs/handoff-s.md` (not created yet when this was written). Never write S's file.

Written 12 Dec 2026, afternoon, at the end of the first Phase 4 session on the simulator track (Andrei, A, at the keyboard). The next session starts #3 [A3] in a fresh chat.

## State

- **`main` is at `df8b01a`** (pushed): A's work merged with S's `ml/audio-cues` and `ml/rule-twins`. Branches `sim/fp-contracts` and `sim/a1-slice` are pushed and fully merged. Working tree clean.
- **#2 [A2] closed** (`3bcb2c8`): `contracts/python/fp_contracts/` (`ml.py`, `messages.py`, `frame.py`), 33 golden examples. How §7's gaps were filled: comment on https://github.com/krpandrei05/festpulse/issues/2.
- **#1 [A1] closed** (`310032e`, docs fix `56bb7b9`): what was delivered, how to reproduce, and the sample's known limits are in the closing comment on https://github.com/krpandrei05/festpulse/issues/1. Entry points: scene `sim/Assets/FestPulse/Scenes/FestivalSlice.unity`, menu **FestPulse > Export Sample Episode**, `python -m fp_contracts.check_dataset contracts/dataset-sample --draw <out>`.
- **Tests:** `pytest` in `contracts/` (68) and in `ml/` (61, S's) pass on `main`; 15 EditMode tests pass in Unity (`FestPulse.Sim.Tests.EditMode`).
- **#13 [A8] is implemented** (done in a separate session): PR https://github.com/krpandrei05/festpulse/pull/28 from `sim/a8-rule-twins` awaits S's review; close #13 once S approves and it is merged.
- **A's unblocked tickets now:** #3 [A3] (next, no blockers), #9 [A6] (end-to-end tracer; #1 and #2 done). #7 [A4], #15 and #19 wait for #3; #10 waits for #9; #14 [A9] waits for #9 (its pure core can start earlier with stub candidates); #16 [A11] waits for #6 [S6] (no `config/cues/` on `main` yet).
- **After a fresh clone,** the Rocketbox binaries (409 MB, git-ignored) must be fetched before Unity opens the scene: `python sim/tools/fetch_rocketbox.py`. Only their `.meta` files and `LICENSE.md` are in git.

## Decisions taken in this session, with reasons not written elsewhere

- **The festival grounds are a field of bare earth, not sand, and nothing in the perimeter is by the sea** (Andrei's correction; `docs/design-decisions.md` §4 and `CONTEXT.md` fixed in `56bb7b9`). The ticket text and the festival's name had misled the first scene. Rule for #3 and later: research how the real site looks (official map, press photos, YouTube aftermovies viewed frame by frame in the in-app browser, as Andrei suggested) before modelling terrain, stages or structures.
- **A stage crowd mostly dances in place** (Andrei's correction): about 70% dancing, 20% standing, both facing the stage, 10% walking only in a band behind the crowd (`CrowdSpawner`). Applies to every crowd in `sim/`, including data exports and #19's large crowd.
- **Rocketbox, not Mixamo, for the slice:** its in-place clips include walks, idles and dances (`*_dancing_cool/neutral/silly/aggressive`, `cheer`, `claphands`, `wave`). Missing and still needed from Mixamo: jumping, moshing, falling/lying, fighting (#8, #16, #17). Rocketbox also has `Medical_*` avatars for the medic.
- **Rocketbox's own `FixRocketboxMaxImport.cs` is not used** (built-in pipeline only). `sim/Assets/FestPulse/Editor/RocketboxImport.cs` sets Humanoid rigs, looping clips (only walks keep root motion), `hipoly` LOD, and builds HDRP/Lit materials (menu FestPulse > Rocketbox). The FBXs carry four LODs (`hipoly` … `ultralowpoly`), useful for #19.
- **COCO face points are head-bone offsets** measured on `Male_Adult_01` (Rocketbox has no eye or jaw bones; the Biped head bone's axes are twisted, so offsets are converted to bone axes once in `Awake`, in the bind pose). Values are in `PersonAgent.cs`.
- **Rendering for export:** capture cameras stay enabled with a `RenderTexture` target and are read at `WaitForEndOfFrame`, the same instant the labels are sampled. `Camera.Render()` is not used; `RenderPipeline.SubmitRenderRequest` under HDRP was not tested (Unity's docs contradict each other).
- **Sample episode shape:** sensor ids `c0`/`c1`, 1280x720, vertical FOV 60 degrees, drone at 65 m pitched 60 degrees, clip at 10 fps, 40 label frames, `image_every` 2. At 65 m a person is about 8 px tall: the small-person risk G1 measures.
- **No preview PNGs were committed** for #1's "screenshot in the PR" criterion (no PR in the fast-forward workflow, and `gh` cannot upload images); the overlays were checked in-session and the closing comment says how to reproduce them.

## Pitfalls met (save time next session)

- **Never `git switch main` while Unity is open on `sim/`:** `main` may lack the branch's files and Unity would see them vanish. Integrate with `git merge origin/main` on the `sim/...` branch (S also merges into `main`, so fast-forward often fails), then `git push origin sim/<branch>:main` and `git branch -f main origin/main`.
- **UnityMCP:**
  - `execute_code` blocks `AssetDatabase.DeleteAsset`; use `manage_asset` with `delete` (it works on folders too).
  - `manage_asset rename` reported a failure but did rename; check the result before retrying.
  - `execute_code` compiles with CodeDom (C# 6): write `UnityEngine.Object`, not `Object`, and avoid newer syntax.
  - Run dependent Unity calls one after another, not in parallel: a parallel delete ran before the call that replaced the asset and left the ground pink.
- **Unity console noise:** "Failed to find entry-points" (Burst cache sharing violation) and the MCP "WebSocket is not initialised" warning are transient and harmless. The `ImportFBX` warning about 4 unweighted hair vertices on `Female_Party_02` is harmless.
- **The network drops often** (GitHub and PyPI timeouts): run long downloads in the background with retries. Python 3.10 compatibility of `fp_contracts` is still unchecked for that reason (3.14 checked).

## Open

- **S has not been told yet** about the docs correction (`56bb7b9`), the new `fp_contracts.dataset`/`check_dataset`, or that #11 [S3] is unblocked. Andrei has a ready prompt for S's chat (given at the end of this session); confirm it was sent.
- **Not yet announced to S either:** the Phase 3 `docs/` changes in `c19e3cf` (carried over from the previous handoff, still open unless Andrei sent the earlier prompt).
- **The stage in the slice is a placeholder black block.** Real stage shapes, the FOH tower, bars and gates come with #3 from the sources below.
- **The G3 time and the drone input size** are still open (`docs/plan.md`, `docs/design-decisions.md` §10.4).

## Carried over from earlier handoffs (still true)

- **MCP for Unity** is registered in Claude Code as `UnityMCP` → `http://127.0.0.1:8090/mcp` (8080 is central's port). It works only while the Unity editor is open with the MCP window's session active, and Claude Code loads MCP tools at session start: open Unity before starting the session. It worked all through this session.
- `apps/` (URP) does not exist yet; when created, copy the same MQTTnet DLL and check the first IL2CPP Android build (may need `link.xml`); see `docs/architecture.md` §2. MQTTnet against Mosquitto is unchecked (first needed in #9 [A6]).
- Site sources for #3:
  - official 2026 festival map image: https://beachpleaseapp.b-cdn.net/site/camping/festival-map-2026.webp
  - NIBIRU interactive map: https://nibiru.net/en/map (its entities API returns 401 when called directly; read coordinates from the page's own network responses in a browser)
  - OpenStreetMap venue outline: way 1366545872 (Overpass API)
  - web search found no aerial photo or terrain description; YouTube aftermovies are the best visual source left.
- Laptop (A): 32 GB RAM, RTX 4070 Laptop (8 GB VRAM), Docker Desktop with WSL2, an Ubuntu WSL2 distribution. Python 3.14 (default), 3.12 and 3.10 are installed (`py -0`). The repo `.venv` (git-ignored) has `fp-contracts[dev]` and `festpulse-ml` installed in editable mode.

## How the user likes to work

- Talk in Romanian; every file, comment and commit in English. The teammate is S (Solomon), never T.
- Questions in numbered rounds, a recommendation after each, terms explained plainly. Write ticket references as "#n [Key]" (e.g. "#3 [A3]"): GitHub numbers and ticket keys differ.
- Verify facts on the web or through `unity_reflect`/`unity_docs`, not from memory; read the Unity console after every script change.
- GUI work: do through UnityMCP what it can do; otherwise one checkpoint at a time, confirmed with a screenshot.
- Commit and push only when asked. A's code goes on a `sim/...` branch and reaches `main` when it works. `docs/` changes are announced to S before committing.
- When starting a ticket: `gh issue edit <n> --add-assignee @me`; when done: a comment with what was delivered, then `gh issue close`, and tell S if it unblocks him.

## Suggested skills

- `mattpocock-skills:tdd`: #3's pure logic (geo origin ↔ site frame conversion, `config/site.yaml` loading and validation, polygon helpers), and #14 [A9]'s incident logic.
- `mattpocock-skills:codebase-design`: before laying out the `site.yaml` loaders (one shared schema read by the simulator, services and apps, `docs/architecture.md` §5) and before `services/` in #9 [A6].
- `mattpocock-skills:research`: only if the site's real look needs more than the map and a few video frames (the plan asks to keep research light).
- `mattpocock-skills:domain-modeling`: if #3 introduces terms (zone kinds, restricted areas, landmarks) that belong in `CONTEXT.md`.
- `mattpocock-skills:prototype`: #19 [A14], the large crowd with GPU animation.
- `mattpocock-skills:diagnosing-bugs`: when something misbehaves and the cause is not obvious (#9's end-to-end tracer especially).
- `mattpocock-skills:handoff`: at the end of the next session; the user types it with a slash (it is not in the agent's skill list). Save only to `docs/handoff-a.md`.
