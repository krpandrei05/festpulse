# Handoff

## Phase 0 – Close open decisions (done 11 Dec 2026)

**Result:** every open item in section 12 of `docs/design-decisions.md` is decided; only consciously deferred items remain. Both of us agreed.

**Where to read it**
- `docs/design-decisions.md`: every decision, marked "decided 11 Dec" in the section it belongs to.
- `CONTEXT.md`: the glossary (detection, candidate, incident, alert, zone, edge node, central node, scenario, stage cue, readiness level). Use these terms in code and docs.
- `docs/adr/`:
  - 0001 Unity over Unreal;
  - 0002 drone edge compute at the ground station;
  - 0003 HDRP for the simulator, URP for the apps;
  - 0004 edge nodes as containers, one shared GPU inference service on the laptop.

**Decisions Phase 1 must build on**
- Three programs: the simulator (HDRP, `sim/`), the apps (one URP project in `apps/`, Control and Field scenes), and the services. The apps never read the simulator, only MQTT.
- The whole Beach, Please! 2026 site is modelled (3 stages: main, The Essence, NIBIRU Arena); scenarios take a zone as a parameter.
- Alerts are scoped to zones. MQTT topics and central state are partitioned by zone, so more central nodes later means more processes.
- Edge nodes, central and the broker are Docker containers under Compose; the same images must also run on k3d. Edge code calls inference through an interface, never a local GPU directly.
- Everything runs on one laptop (RTX 4070, 8 GB video memory); the teammate's laptop is the standby.

**Deferred, to pick up**
- **Phase 1:** the MQTT topics and schemas; the training-data format exported by the simulator (decided together with the teammate).
- **Phase 1 and Phase 5:** drones going to charge (coverage gaps, replacement launch, handover of a beacon or incident drone).
- **Apps:** zone escalation (when a zone's team asks for reinforcements, who receives it, what neighbours see).

**Checkpoints already fixed**
- Fri 11 Dec, evening: the first simulator frame goes through a pretrained `yolo11n` (realism check).
- Sat 12 Dec, 12:00: VAT crowd works, or fall back to a few hundred Animator characters.
- Sat 12 Dec, 18:00: the fight model beats the asymmetric-motion rule, or the demo uses the rule.

**Environment notes**
- `gh` is not installed on Andrei's laptop (`winget install --id GitHub.cli`, then `gh auth login`); the issue tracker needs it from Phase 3.
- Docker Desktop is installed with the WSL2 backend; GPU access in containers is not yet checked (Phase 7).

**Next:** Phase 1 – Architecture and contracts, in a new session, with `engineering:system-design`.
