# Handoff: Phase 0 done → Phase 1 (Architecture and contracts)

Written 11 Dec 2026, at the end of the Phase 0 session. The next session runs Phase 1 as described in `docs/plan.md`.

## State

- Phase 0 is closed and agreed by both of us. Commits `1930f76` (decisions, glossary, ADRs) and this handoff are on `main` at https://github.com/krpandrei05/festpulse.
- No code exists yet. `sim/`, `apps/`, `services/` and `ml/` are not created.

## Read first

1. `docs/plan.md`: Phase 1 scope and the working rules.
2. `docs/design-decisions.md`: all product decisions. Section 12 lists what is deferred, three items of which belong to Phase 1.
3. `CONTEXT.md`: the glossary. Use its terms in `docs/architecture.md` and in topic and schema names.
4. `docs/adr/0001` to `0004`.

## What Phase 1 must respect (pointers, not repeats)

- MQTT topics and central state partitioned by zone: design-decisions section 7, "Central nodes".
- Edge code reaches inference through an interface, never a local GPU: ADR-0004.
- The same container images must run under Compose and k3d, with configuration from environment variables: design-decisions section 7, "Deployment and containers".
- The apps never read the simulator, only MQTT: design-decisions section 7.
- Edge sends data, not video; video only on request: design-decisions section 3, principle 4.
- The training-data format is decided together with the teammate, who owns `ml/`.

## Deferred items to settle or carry forward

All are in design-decisions section 12: the MQTT topics and schemas plus the training-data format (Phase 1), drones going to charge (Phase 1 and Phase 5), and zone escalation (apps).

## Not recorded elsewhere

- **Laptop (Andrei):** 32 GB RAM, RTX 4070 Laptop (8 GB). Docker Desktop is installed with the WSL2 backend but was not running when checked; GPU access from a container is still unchecked (Phase 7). An Ubuntu WSL2 distribution also exists.
- **`gh` is not installed** (`winget install --id GitHub.cli`, then `gh auth login`). The issue tracker needs it from Phase 3.
- **Site sources for building the world (Phase 4):**
  - official 2026 festival map image: https://beachpleaseapp.b-cdn.net/site/camping/festival-map-2026.webp
  - NIBIRU interactive map: https://nibiru.net/en/map. Its entities API returns 401 when called directly; the point coordinates were read from the page's own network responses in a browser.
  - OpenStreetMap venue outline: way 1366545872 (Overpass API).
- **How the user likes to work:** questions in numbered rounds with a recommendation after each (➡️); the user often asks clarifying questions before deciding, so explain terms (e.g. HDRP, WSL) plainly. Verify facts on the web rather than asking the user. Talk in Romanian; write every file and commit in English.
- **Repo rules in practice:** changes to `docs/` are announced to the teammate before committing; commit and push only when the user asks.

## Suggested skills

- `engineering:system-design`: the Phase 1 skill named in `docs/plan.md`, for `docs/architecture.md`, components and MQTT contracts.
- `mattpocock-skills:domain-modeling`: keep `CONTEXT.md` current as Phase 1 names topics, messages and components; write an ADR only for hard-to-reverse, surprising trade-offs.
- `mattpocock-skills:grilling`: if Phase 1 opens decisions that need the user and the teammate to choose.
- `mattpocock-skills:codebase-design`: for the module boundaries between the teammate's Python modules and Andrei's edge and central services.
- `mattpocock-skills:handoff`: at the end of Phase 1, saved to `docs/handoff.md`.
