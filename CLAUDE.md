## Docs
Start each session with your own handoff (`docs/handoff-a.md` for A, `docs/handoff-s.md` for S; the other one if yours does not exist yet), then the current phase in `docs/plan.md`. Write only your own handoff file, so parallel sessions never overwrite each other.
- `docs/design-decisions.md`: product decisions and their reasons; check it before any design choice.
- `docs/architecture.md`: components, repo layout, MQTT contract, ML interfaces; check it before writing code or touching `contracts/`.
- `CONTEXT.md`: domain terms. `docs/adr/`: decisions with their trade-offs.

## Rules
- Language: talk to the user in Romanian; write every file, code comment and commit in English.
- Ownership: Solomon (S), the teammate, owns `ml/`; Andrei (A) owns `sim/`, `services/`, `apps/`; `contracts/` is shared (`docs/architecture.md` §13). Edit only the folders of the person at the keyboard; one exception: A writes `intrusion-polygon` and `density-threshold` in `ml/festpulse_ml/rules/` through a PR that S reviews (`git config user.name`).
- `docs/` changes are announced to the other person before committing.
- Branches: each person works on their own branch (`ml/...`, `sim/...`) and merges to `main` when a piece works.

## Agent skills
### Issue tracker
Issues live in GitHub Issues for krpandrei05/festpulse, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.
### Triage labels
Uses the five default labels: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix. See `docs/agents/triage-labels.md`.
### Domain docs
Single-context: one `CONTEXT.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
