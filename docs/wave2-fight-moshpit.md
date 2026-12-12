# Wave 2 of training data: a realistic fight and moshpit (design)

Design only, written 12 Dec 2026 (night) by A's session. Nothing here is built yet. It replaces the fake scenarios of `sim/Assets/FestPulse/Runtime/Fight.cs` (three people lunging on a ring, one punch clip) and `Moshpit.cs` (twelve walkers evenly spaced on a 3.5 m ring) **for the dataset only**. Ticket: #17.

## Decisions (Andrei, 12 Dec)

| Question | Decision | Why |
|---|---|---|
| How the baked neighbours move (pit opening, bystanders backing off) | Baked people within 6–8 m of the event are swapped at the episode's start for `PersonAgent`s with the same avatar, position and dance phase | Baked flipbooks cannot move; sliding them would show sliding feet; a pre-opened hole loses the "crowd opens" and "bystanders back off" signals |
| Falls and collisions | Mixamo clips only, triggered on capsule contact; no ragdoll | Predictable, exact labels, fits the time left; 2–3 variants of each reaction (plus mirroring) against repetition |
| Where wave 2 goes | Data for S only (`DatasetGenerator`); the live demo keeps keys B/M as they are | Training data is what S needs; the demo is not touched before Sunday |
| Normal moshpit kinds | Both: chaotic (gas-like) and circle pit (vortex), after Silverberg et al. (2013) | Matches real pits and both branches of `cyclic-motion@1` (circular, repeating) |

## What the rules can see

Drones fly 46–75 m: a person is about 35 px tall. `asym_motion.py` and `cyclic_motion.py` work on ground tracks (pelvis on the ground) and on "down"; keypoints count only below 20 m (`KP_MAX_CAMERA_HEIGHT_M`). A punch moves arms, not the pelvis. **Realism must show in how bodies travel**, so the choreography below is written as pelvis motion first, clips second.

## 1. Mixamo clips

Only `Punching` and `Falling Back Death` are confirmed (already in `sim/Assets/ThirdParty/Mixamo/`). The other names are search terms from memory, **not verified** (Mixamo needs a login): the Role column says what the clip must do, so pick the nearest clip if the name differs.

Download settings: X Bot, FBX for Unity, 30 fps, Without Skin. Locomotion **In Place** (the script drives speed and heading); reactions **with** root motion (the displacement is the point). Mirror in the Unity import for left/right variants. Each becomes a state in `Person_m.controller` and `Person_f.controller`.

| Used in | Mixamo (search) | Role |
|---|---|---|
| Fight | `Fighting Idle` | guard, side steps in place |
| | `Punching` (have), `Hook Punch`, `Cross Punch`, `Boxing` | 3–4 different blows |
| | `Pushing` / "shove" | two-handed shove |
| | `Head Hit`, `Stomach Hit`, "hit reaction" | reaction to a blow, 2–3 variants |
| | `Stumble Backwards` | shoved, staggers 0.8–1.2 m back |
| | `Falling Back Death` (have), `Falling Forward Death`, "knocked down" | the final fall |
| | `Getting Up` / `Standing Up` | gets up (variant where the victim does not stay down) |
| | "angry gesture" / "arguing" | the argument before |
| Bystanders | `Walking Backwards` | back off facing the incident |
| | `Terrified`, `Pointing`, "texting" / "phone" | watch, point, film |
| | `Waving` (both arms) | call for help |
| | "kneeling" / "helping up" | someone helps the fallen person |
| Moshpit | `Running`, `Fast Run`, `Slow Run` (In Place) | run at 2–4 m/s |
| | `Jumping` / "jump in place" | the ring jumping at the edge |
| | `Shoved Reaction With Spin`, `Stumble Backwards` | collision |
| | "tripping" / "stumble fall" / `Fall Flat` | trips and falls forward |
| | `Getting Up` | gets up in under 2 s |

## 2. Choreography

t0 is the scenario's start inside a 20 s clip. Common setup: baked people within 6–8 m become `PersonAgent`s; collisions are handled by a simple separation rule between capsules, no physics engine.

### Fight (2 people: A attacks, B is the victim)

| Time | What happens |
|---|---|
| t0 → +3 s | Argument: A and B face each other 1 m apart; little body motion. |
| +3 → +4.5 | A shoves B, who staggers 0.8–1.2 m back. People within 2 m turn toward them after 0.3–0.8 s. |
| +4.5 → +6 | B shoves back and closes in. Bystanders back off 2–4 m at 1–1.3 m/s, each starting at a different moment. In ~40% of episodes 3+ people flee at ≥ 2.5 m/s. |
| +6 → +12 | Exchange: circling in guard (0.8–1.2 m/s), a blow every 0.8–1.4 s, lunges of 0.4–0.6 m, B hits back in ~30%, then a clinch with a 1 m shove. |
| +12 → +13.5 | Knock-down: B falls backward or forward. |
| after | 70%: B stays down. 30%: gets up after 4–6 s and staggers away. A leaves or is pulled away by a friend. After 3–5 s, 1–2 bystanders come and kneel by B. |

Variants: one-sided (B only defends, then A chases 2–4 m). Hard negatives: someone pushing through the crowd, two friends roughhousing, three people jumping hard.

### Chaotic moshpit (gas-like)

The drop is at t0 and goes into `stage.drop_times_s`.

| Time | What happens |
|---|---|
| −4 → 0 s | The crowd opens: the ring steps back at 0.8 m/s leaving a hole of radius 3–5 m; people at the edge jump. |
| 0 → +1 | 20–30 people rush in at once, at 3–4 m/s. |
| +1 → +12 | Chaos: 2–3.5 m/s, each changes heading every 0.7–2 s and bounces off the ring, whose person is shoved in turn. A collision above 1.5 m/s relative speed plays the shove reaction on both and deflects them. Each mosher trips with ~3%/s: down 0.8–2 s (under 3 s in all), 1–3 neighbours stop and pull them up. |
| +12 → +15 | Speed decays; moshers drift back to the ring and the crowd closes at 0.6 m/s. |

### Circle pit

Same opening, radius 5–8 m. Everyone runs the same way at 2.5–4 m/s, each on their own radius (0.4–0.9 R), with overtakes, lane changes and bumps. About 10% run against the flow or cut across.

### Moshpit with an incident

Starts as a normal pit (either kind). The victim falls at +4…+9 s after a collision and stays down to the end. Then:
- 50%: the pit goes on around them; runners swerve at 0.6 m, some trip over them;
- 30%: after 2–4 s, 2–4 people stop, make a protective ring around the victim and wave;
- 20%: the pit breaks up and people run away from that point at more than 2 m/s.

## 3. What the generator writes (format: `docs/architecture.md` §11)

**Events**
- `fight`: `t_start` = first shove, `t_end` = last contact, `center`, `person_ids` [A, B], `roles` aggressor/victim.
- `fallen_person` for B, with the same time convention as wave 1 (the moment the fall is triggered).
- `flight_from_point` when 3+ people flee: `center` = where they start from, `person_ids` = those fleeing.
- `moshpit_normal`: `t_start` = the drop, `t_end`, `center`, `radius_m`, `person_ids` = the moshers.
- `moshpit_incident`: the same fields, plus `roles` {victim} and a `fallen_person`.

**Proposed new fields (additive; agree with S before building)**
- `"style": "chaotic" | "circle"` on moshpit events;
- `"falls": [{"pid", "t_down", "t_up"}]` on `moshpit_normal`, for the short falls;
- an incident pit is labelled `moshpit_normal` up to the victim's fall and `moshpit_incident` from it; S applies the 3 s delay in evaluation.

**Per frame**
- `activity`: `fighting` (A, B), `fallen`, `fleeing` (≥ 2 m/s), `walking` (backing off slowly), `waving_for_help`, `moshing`, `jumping` (the ring).
- `posture: down` from landing to halfway through the get-up clip.
- The enum values exist in the contract; `sim` only adds `Fleeing` and `WavingForHelp` to `PersonActivity`.

**Mix (proposed):** 40 fights (10 one-sided), 30 chaotic pits, 20 circle pits, 25 incident pits, 15 hard negatives. The protective-ring variant goes to test only, as a scenario unseen in training.

## 4. Risks against S's rules

1. **A real fight travels too little.** `asym-motion@1` asks for ≥ 1.2 m/s along the path over more than 1.6 s of a 4 s window, a back-and-forth path (straightness ≤ 0.5) and a spread of ≥ 0.35 m, at least twice the crowd's around it. Hence the circling, lunges and shoves. Measure pelvis speed from the labels on a small sample before the big export, and tune with S.
2. **Bystanders must not look agitated.** Backing off in a straight line does not count, and the rule tolerates at most 1 agitated person within 6 m. If they hesitate, step back and forth or dance a lot, the fight reads as a pit and is not reported.
3. **The start and end of a pit can raise false fights** (2–4 agitated, few around). Everyone enters at the drop together and leaves gradually with decaying speed.
4. **Short falls in a normal pit** must stay under `down_s` = 3 s, otherwise a normal pit becomes an incident: exactly the false alarms DD §8 names as the main metric.
5. **The protective ring stops the pit:** agitated count drops and the pit may no longer be reported. The incident then rests only on detecting the fallen person, which today fails in a pit for people lying diagonally. The biggest risk: the data needs victims in every orientation, occluded by runners.
6. **Fleeing bystanders** (≥ 3, ≥ 2 m/s) raise the `flight` signal, right for a fight. The same signal can fire at the end of a normal pit if moshers leave fast in one direction.
7. **Cost.** 40–80 `PersonAgent`s with precise labels (mesh baked every frame) slow the export. Precise labels only for the scenario's people; the others use capsules.

## Still open

- The new event fields and the thresholds to tune: with S.
- Mixamo names: confirmed by Andrei at download.
- Build order and the branch for it: after wave 1's export ends (Unity is busy with it).
