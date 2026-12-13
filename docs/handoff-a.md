# Handoff (A): Phase 4, #3 [A3] done; live demo work running (#8, then #17)

A's handoff file. S keeps his own in `docs/handoff-s.md`. Never write S's file.

Written Saturday 12 Dec 2026, about 17:20, by the session that did #3 [A3] (Andrei, A, at the keyboard). Demo at 20:00.

## State

- **#3 [A3] is closed, `main` is at `4eb200d`.** What was delivered and its limits: the closing comment on https://github.com/krpandrei05/festpulse/issues/3 and commits `a2d561b`, `c091448`, `7e46324`, `4eb200d`. That comment describes `fences` as first written; `4eb200d` changed them (see `docs/architecture.md` §5).
- **Another session is working in this folder** on branch `sim/a5-live-fall` (live episode writing, then the fall of #8 [A5]), with uncommitted changes. Do not switch branches or edit its files.
- **Not verified in Unity when this was written:** the `fences` changes in `SiteConfig.cs` and `BuildSite.cs` (`7e46324`, `4eb200d`) came after the last EditMode run (37 passing) and the last Build Site.
- **Tests on `main`:** `contracts/` 94, `services/central` 99 (not installed in `.venv`: run with `PYTHONPATH=services/central`). In `ml/`, the tests that need `ultralytics` or `websockets` fail here only because the root `.venv` lacks them.

## Tonight

S's plan and decisions: `docs/handoff-s.md`, "Decisions for the 12 Dec evening demo", and `ml/demo/README.md`. Targets: live writing, fall by 18:15, moshpit and fight by 19:15, rehearsal 19:15–19:40, freeze 19:45. What is not stable at 19:15 leaves the demo; priority fall, large world, moshpit, fight.

Andrei splits the work over several chats and does not want one chat to take everything:

1. Unity: live writing, then the #8 scenario (started).
2. Demo screen setup on A's laptop (`ml/.venv`, CUDA torch; ask before downloading). Not known whether started.
3. #17 [A12] scenarios, only after chat 1 has committed: one Unity editor, so Unity chats cannot run at the same time.

#8 and #17 **stay open** after tonight (their Kaggle exports are not part of the demo). #7 [A4] is skipped on purpose although it blocks #8. After 20:00: #7 (S waits for it for G2), then the rest of #8 and #17.

**Mixamo clips** are in `sim/Assets/ThirdParty/Mixamo/` (`X Bot@Falling Back Death.fbx`, `X Bot@Punching.fbx`; FBX for Unity, without skin). No separate lying clip: hold the last frame of the fall. The `.fbx` files must stay out of git. To get more: the in-app browser is signed in to mixamo.com; each download opens a save dialog that only Andrei can confirm.

## Notes on the site not written elsewhere

- The scene is output of **FestPulse > Build Site**: change `config/`, `sim/Assets/FestPulse/Scenery/` or `Editor/Site/`, then build again. It is about 33 MB and ignored by git (`sim/.gitignore`).
- Positions were georeferenced from the official 2026 map (about 10 m); stage heights are estimates; the position of The Essence is assumed. The main stage shape follows a photo Andrei supplied.
- The main stage front barrier exists twice: in stage coordinates in `BuildSite.cs` and as `front-barrier-main` in `config/site.yaml`. The other two barriers are built from `site.yaml`. The scene's perimeter fence has gaps at the gates; the `perimeter` line in `site.yaml` is closed, as S asked.
- `sim/Assets/Tests/EditMode/FrameLabelerTests (1).cs~` is an old duplicate test file that was renamed so Unity ignores it. Untracked; delete only if Andrei says so.
- S was to be told about the `docs/design-decisions.md` §4 correction (NIBIRU Arena is the south-centre stage) and the new `fences` line in architecture §5. Messages were drafted for Andrei to send; confirm they were.

## Pitfalls

- **Never `git switch main` while Unity is open on `sim/`.** Integrate with `git merge origin/main` on the `sim/...` branch, then `git push origin sim/<branch>:main` and `git branch -f main origin/main`. S pushes to `main` often: fetch right before pushing.
- **UnityMCP** (`http://127.0.0.1:8090/mcp`) drops when the editor restarts or its server stops; Andrei starts it from Window > MCP for Unity. Right after entering Play mode on `FestivalSite` the ping goes unanswered while the crowd spawns: retry.
- `execute_code` compiles with CodeDom (C# 6) and blocks `AssetDatabase.DeleteAsset` (use `manage_asset` delete). To capture a disabled camera: set `targetTexture`, call `Render()` several times, `ReadPixels` into a PNG; `manage_camera` does not find `DontSave` objects.
- Without the fill light, shadows in the HDRP scene go black (no baked bounce light).
- `ml` test `test_under_50_ms_for_a_busy_window` can fail while Unity loads the machine.

## Carried over (still true)

- After a fresh clone, run `python sim/tools/fetch_rocketbox.py` before Unity opens a scene.
- A stage crowd mostly dances in place (about 70% dancing, 20% standing, 10% walking at the back). The grounds are bare earth, not sand or beach.
- `apps/` (URP) does not exist yet; MQTTnet against Mosquitto is unchecked (#9 [A6]).
- Open: the G3 time and the drone input size (`docs/plan.md`, `docs/design-decisions.md` §10.4).
- Laptop (A): 32 GB RAM, RTX 4070 Laptop (8 GB VRAM), Docker Desktop with WSL2. Root `.venv` has `fp-contracts[dev]` and `festpulse-ml` editable.

## How the user likes to work

- Talk in Romanian; every file, comment and commit in English. The teammate is S (Solomon, also called Stefan).
- Questions in numbered rounds with a recommendation each, terms explained plainly. Ticket references as "#n [Key]".
- Verify facts on the web or with `unity_reflect`/`unity_docs`; read the Unity console after every script change.
- Commit and push only when asked. `docs/` changes are announced to S before committing.
- When starting a ticket: `gh issue edit <n> --add-assignee @me`; when done: a comment with what was delivered, then close.

## Suggested skills

- `mattpocock-skills:diagnosing-bugs`: when the live chain or a scenario misbehaves and the cause is not obvious.
- `mattpocock-skills:tdd`: pure logic (episode writer order and flush, scenario timing, #14 [A9] incident logic).
- `mattpocock-skills:codebase-design`: before laying out `services/` for #9 [A6].
- `mattpocock-skills:domain-modeling`: if new terms belong in `CONTEXT.md`.
- `mattpocock-skills:handoff`: at the end of a session, typed by the user; save only to `docs/handoff-a.md`.

## Update 13 Dec: role views for the demo, web instead of Unity (branch `sim/a16-field-web`, not committed)

- **Deviation from plan Phase 6 (#20, #21):** the Unity apps were not started, so the Field phone is a web page, `apps/field-web/index.html`, served by S's demo server at `/field` (same websocket as the control screen). No MQTT, no APK. Details and known debt: `apps/field-web/README.md`.
- The medic flow works end to end (checked in a browser on `--demo`): Confirm on the control screen dispatches the proposed team, the phone shakes and beeps, the team taps Accept → On my way → Arrived → Resolved; each step has its timer and lands in central's timeline as the team.
- Changes in `ml/` (S's): field commands with a team actor, auto-dispatch on confirm, `/field`, incident `timeline` and `teams` in the snapshot, landmarks from `config/site.yaml` when the site file has none (the live festival site had none: the place in words was only the zone), a demo landmark. Tests in `ml/tests/test_control_demo.py` (23 pass). **S reviews them before they reach `main`**; the patch applies on `ml/integrate`, with only the test file's end in conflict (both appended tests).
- Not tested on `ep-live`: the live detector needs the GPU, busy with the Unity export.
- Debt: the demo server belongs in `services/` and the apps on MQTT (architecture §6.7); "On scene" is a tap, not set by position.

**Run it without touching Unity's episodes** (worktree code, `ml\.venv` only read, labels only so no GPU, port 8767 so the demo servers on 8765 (live) and 8766 (synthetic) stay free):
```powershell
$wt = "C:\Users\Admin\Desktop\UPB_CTI\Hackathons\Hackstage 2026\FestPulse\festpulse\.claude\worktrees\sim-a16-field-web"
$env:PYTHONPATH = "$wt\ml;$wt\ml\scripts;$wt\contracts\python;$wt\services\central"
& "C:\Users\Admin\Desktop\UPB_CTI\Hackathons\Hackstage 2026\FestPulse\festpulse\ml\.venv\Scripts\python.exe" "$wt\ml\demo\server.py" --demo --port 8767
```
Then `http://localhost:8767/field` (phone) and `http://localhost:8767/` (control). The synthetic fall comes at ~31 s and the episode ends at 90 s: sign in as Medic M2 first.
