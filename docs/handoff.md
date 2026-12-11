# Handoff: Phase 2 (A) done → Phase 3 (Tickets)

Written 12 Dec 2026, at the end of Andrei's (A) Phase 2 session. The next session is Phase 3 in `docs/plan.md` (A + T, `to-tickets`). The teammate's (T) Phase 2 status is not known from this session; ask.

## State

- A's Phase 2 is done; see `git log b4edec1^..56a3f51` on `main`:
  - `CLAUDE.md` rewritten (19 lines: doc pointers, language and ownership rules, agent skills).
  - Unity 6.3 LTS (6000.3.30f1) installed with Android and Windows build support; recorded in `docs/design-decisions.md` §4.
  - HDRP simulator project created in `sim/`, with MCP for Unity v10.3.0 pinned in `sim/Packages/manifest.json`, and a root `.gitignore`.
  - MQTTnet 4.3.7 verified in Unity: see `docs/architecture.md` §2 (the line under the component table) and `sim/Assets/Plugins/MQTTnet/README.md`.
- `apps/` (the URP project) is not created yet. When it is: copy the same MQTTnet DLL, and check the first IL2CPP Android build (may need a `link.xml` for MQTTnet).
- `sim/` still holds HDRP template leftovers (`Assets/TutorialInfo/`, `Assets/Readme.asset`, `Assets/OutdoorsScene.unity`); delete or replace them when the world is built in Phase 4.

## Local setup not in the repo

- **MCP for Unity is registered in Claude Code at local scope** (in the user's `~/.claude.json`, for the `festpulse` folder only) as `UnityMCP` → `http://127.0.0.1:8090/mcp`. Port 8090, not the default 8080, because 8080 is central's HTTP port (`docs/architecture.md` §14).
- The plugin's setup wizard first registered 8080. If anyone presses Configure again in the Unity window, check with `claude mcp get UnityMCP` that the URL is still 8090. The Unity window's "Configured" light only checks that an entry exists, not the port.
- The MCP server runs only while the Unity editor is open (Window → MCP for Unity → Toggle MCP Window; "Session Active (sim)" green; Start Server if not). Claude Code loads MCP tools at session start, so **open Unity before starting a session that needs UnityMCP**. An end-to-end read of the scene through UnityMCP worked in a fresh session.
- Only Claude Code was configured as an MCP client (the wizard pre-ticks every detected tool). The plugin's "Install Skills" button was not used.
- The terminal `claude` CLI has an expired login, so `claude -p` fails until the user logs in again there; the desktop app works.
- `gh` is now installed and logged in (needed for issues in Phase 3).
- Docker Desktop was not running; MQTTnet against Mosquitto is still unchecked (Phase 5, with `deploy/`).

## Decisions taken in this session, with reasons not written elsewhere

- **Staying on Unity 6.3 LTS although 6.7 LTS shipped on 9 Dec 2026:** 6.7 was 3 days old and MCP for Unity v10.3.0 predates it.
- **HDRP despite Unity Hub's "HDRP is deprecated" warning:** the warning applies from Unity 7.0. ADR-0003 already accepts HDRP's maintenance mode; URP in 6.3 has no built-in volumetric fog, which the night realism needs.
- **The MQTTnet smoke test uses MQTTnet's in-process broker** on `127.0.0.1:18830` (loopback, so no firewall prompt), so it runs without Docker.

## Carried over, still open

- `docs/architecture.md` §19: T's open points close at the latest in Phase 3; point 5 (which rule twins T takes) affects the work split.
- `docs/architecture.md` §13 suggests moving a minimal data-mode export in Phase 4A to right after "a small crowd" and "cameras"; decide it in Phase 3.
- The realism test grew (ML gate G1 in `docs/plan.md`; `docs/architecture.md` §19 point 7): drone frames at 50, 70 and 120 m with two fields of view, compared at 640, 1280 and 2×2 tiling. People may be only a few pixels tall from drones.
- Site sources for building the world (Phase 4):
  - official 2026 festival map image: https://beachpleaseapp.b-cdn.net/site/camping/festival-map-2026.webp
  - NIBIRU interactive map: https://nibiru.net/en/map (its entities API returns 401 when called directly; point coordinates were read from the page's own network responses in a browser)
  - OpenStreetMap venue outline: way 1366545872 (Overpass API)
- Laptop (A): 32 GB RAM, RTX 4070 Laptop (8 GB VRAM), Docker Desktop with the WSL2 backend (GPU in containers unchecked, Phase 7), plus an Ubuntu WSL2 distribution.

## How the user likes to work

- Talk in Romanian; every file and commit in English.
- Questions in numbered rounds with a recommendation after each; explain terms plainly, and state proposed defaults explicitly when asking anyone to confirm something.
- Verify facts on the web rather than from memory (this session's first answer on the latest Unity LTS was outdated).
- Step-by-step guidance for GUI work, one checkpoint at a time, confirmed with screenshots.
- Commit and push only when asked. A's work goes on a `sim/...` branch and is fast-forwarded into `main` when it works. `docs/` changes are announced to T before committing.

## Suggested skills

- `mattpocock-skills:to-tickets`: Phase 3 (two parallel tracks, vertical first slices, cross-track dependencies), as `docs/plan.md` says.
- `mattpocock-skills:domain-modeling`: if ticketing names new concepts that belong in `CONTEXT.md`.
- `mattpocock-skills:handoff`: at the end of Phase 3, saved to `docs/handoff.md`.
