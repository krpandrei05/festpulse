# Handoff: Phase 1 done → Phase 2 (Setup)

Written 11 Dec 2026, at the end of the Phase 1 session. The next session runs Phase 2 for Andrei (A), as described in `docs/plan.md`.

## State

- Phase 1 is done: `docs/architecture.md` is written. The same commit updates `CONTEXT.md` (new terms: Track, Sensor, Analyzer, Mission; Candidate and Incident reworded) and section 12 of `docs/design-decisions.md`.
- **The v1 contract is provisional.** The teammate (T) was sent the open points in `docs/architecture.md` section 19, each with a proposed default. If he does not object, the defaults stand; they are closed at the latest in Phase 3 (tickets). Only point 5 (which rule twins T takes) affects the work split.
- No code exists yet. `sim/`, `apps/`, `services/`, `ml/`, `contracts/`, `config/`, `deploy/` are not created; their planned layout is in `docs/architecture.md` section 3.

## Read first

1. `docs/plan.md`: Phase 2 scope and the working rules.
2. `docs/architecture.md`: sections 2–3 (components, repo layout), 4 (conventions), 14 (deployment, env vars).
3. `docs/design-decisions.md` and `CONTEXT.md` as background; `docs/adr/0001`–`0004`.

## Phase 2 notes not written elsewhere

- **`CLAUDE.md` already exists** with an "Agent skills" section from Phase −1 (issue tracker, triage labels, domain docs). Phase 2 extends it instead of replacing it; the plan's limit is about 20 lines, pointing to `docs/`, with the language and ownership rules.
- **Two Unity projects** (ADR-0003): HDRP in `sim/`, URP in `apps/`. Add a Unity `.gitignore` (Library/, Temp/, Logs/, UserSettings/, builds) before the first Unity commit.
- **Unity version:** Unity 6 LTS. `docs/design-decisions.md` section 11 notes that Unity 6.5 drops the x86_64 Android target; check which LTS release to install before installing.
- **Unity MQTT client:** the architecture assumes MQTTnet in Unity; this was not verified. Check it works in Unity 6 during setup, since sim, Control and Field all depend on it.
- **The realism test grew** (`docs/architecture.md` section 19, point 7): besides the first frame through `yolo11n`, render drone frames at 50, 70 and 120 m with two fields of view and compare 640, 1280 and 2×2 tiling. People may be only a few pixels tall from drones.
- **Plan suggestion still pending:** `docs/architecture.md` section 13 suggests moving a minimal data-mode export in Phase 4A to right after "a small crowd" and "cameras". `docs/plan.md` was not changed; decide it in Phase 3.

## Carried over from the Phase 0 handoff

- **Laptop (Andrei):** 32 GB RAM, RTX 4070 Laptop (8 GB). Docker Desktop is installed with the WSL2 backend but was not running when checked; GPU access from a container is still unchecked (Phase 7). An Ubuntu WSL2 distribution also exists.
- **`gh` is not installed** (`winget install --id GitHub.cli`, then `gh auth login`). The issue tracker needs it from Phase 3, so installing it in Phase 2 is sensible.
- **Site sources for building the world (Phase 4):**
  - official 2026 festival map image: https://beachpleaseapp.b-cdn.net/site/camping/festival-map-2026.webp
  - NIBIRU interactive map: https://nibiru.net/en/map. Its entities API returns 401 when called directly; the point coordinates were read from the page's own network responses in a browser.
  - OpenStreetMap venue outline: way 1366545872 (Overpass API).
- **How the user likes to work:** questions in numbered rounds with a recommendation after each; the user often asks clarifying questions before deciding, so explain terms plainly. State proposed defaults explicitly when asking anyone to confirm something (the user caught a message that asked for agreement without saying what was proposed). Verify facts on the web rather than asking the user. Talk in Romanian; write every file and commit in English.
- **Repo rules in practice:** changes to `docs/` are announced to the teammate before committing (announcing, not waiting for approval); commit and push only when the user asks.

## Suggested skills

- `mattpocock-skills:writing-for-agents`: for extending `CLAUDE.md` (named in `docs/plan.md` Phase 2).
- `mattpocock-skills:domain-modeling`: if setup work names new concepts that belong in `CONTEXT.md`.
- `mattpocock-skills:handoff`: at the end of Phase 2, saved to `docs/handoff.md`.
