# hole-events@1 on fp-synth-v3 (13 Dec 2026)

Rule: `ml/festpulse_ml/rules/holes.py`. Scorer: `ml/scripts/holes_eval.py` (matching rules in its docstring).
Detections: S1's G2 cache `~/festpulse-cache/v3-g2` (`-raw` files cut at conf 0.3; the live files hold
only the top 1000 boxes per image, too few for a density map of 5000-9000 people). Both drones of each
clip (counting drone every 2 s, patrol drone every 1 s), one image = one density map, 1 m cells.
Split: `~/festpulse-cache/v3-split.yaml`; tuned on `tuning` only, one run on `verification`.

## Result

| Part | Episodes | Images | Normal pits caught | Incident pits caught | False outputs | False / image | Episodes with a false output |
|:---|---:|---:|---:|---:|---:|---:|---:|
| Tuning (chosen config) | 28 of 31 | 744 | 10 / 17 | 0 / 7 | 6 | 0.008 | 2 |
| **Verification (one run)** | 29 | 812 | **11 / 16** | **0 / 5** | **29** (14 dance, 15 negatives) | **0.036** | 6 |

Tuning lacked 3 episodes (ep-0055, ep-0056, ep-0060): not yet in the cache when the frames were loaded.
The false rate rose from 0.008 to 0.036 per image on verification; 15 of the 29 come from the 3
crowd-only episodes (9 in ep-0058, the densest crowd: density_target 0.97).

The verification run used persistence on 2 images. The merged version asks for the pit to exist
for >= 3 s within 2 m (`persist_s`, `persist_m`); on tuning that gives 9 / 17 pits and 4 false
outputs (0.005 / image) instead of 10 / 17 and 6. Verification was not re-run.

## Tuning steps (tuning part only)

| Config | Pits | Incident | False incidents | False outputs | Note |
|:---|---:|---:|---:|---:|:---|
| first version (fights on, one image; 3 episodes without cache counted as misses) | 13/18 | 0/7 | - | 2214 / 744 images | almost all fights on dancing |
| + persistence on 2 images, ring/crowd ratio >= 1.3 | 10/17 | 2/7 | 32 | 458 fight + 6 pit | |
| fights off, outer ring 4 m | 9/17 | 1/7 | 31 | 6 | |
| **fights off, outer ring 2 m (chosen)** | **10/17** | 2/7 | 32 | **6** | still-person proxy turned off afterwards |
| roundness 0.35, ring ratio 1.2 | 15/17 | 5/7 | 69 | 29 | more pits, 5x the false outputs |
| still-person proxy, 4 images, 0.4 m | 9/17 | 1/7 | 16 | 6 | |

## Findings

- **No person_down in the G2 cache.** Not one `person_down` box in the incident episodes; from 80 m
  straight down the detector does not tell lying from standing. Incident pits therefore come only
  from a person_down that stays inside the pit, and score 0.
- **The "someone stays put inside the pit" proxy fails**: 16-32 false incidents on normal pits
  (moshers fall and stand still for a few seconds too). It is in the code behind `still_inside`,
  off by default.
- **Fights are off** (`fights=False`): a new small hole with 2-4 people in it fires hundreds of
  times on dancing; 0-2 of 8-10 fights caught. Not tuned further, by decision of the session lead.
- Why the missed pits are missed was not checked (no time before the verification run).

## Leak, before the split was read

Before `v3-split.yaml` was available (07:39), a quick look at the labels (people counts within
1.5 / 3 / 5 m of the event centre, and postures) was run on every episode extracted at that time,
ep-0023 to ep-0040, which includes verification episodes (ep-0026, ep-0029, ep-0031, ep-0032,
ep-0035, ep-0037, ep-0039, ep-0040). It was used for orders of magnitude only (crowd 1-2.5/m²,
pits empty within 3 m, fighters with a ~1.5 m gap around them), before any threshold was set, but
it was a look at verification data and is reported here.
