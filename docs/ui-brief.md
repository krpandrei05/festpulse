# UI brief – FestPulse Control, dispatch screen

Status: **approved by S on 12 Dec 2026 with the corrections below; palette from the festival's colours (pink #EE43DF, green #74F84C, white #F0F0F0, navy #0A1230), no logo on screen.** The old screen stays at `/classic` as a fallback.
Mockup: `docs/ui-mockup.html` (static, open it in a browser at 1920x1080).

## 1. Purpose and audience

One screen for the festival dispatch room, shown on a desk monitor and on a projector (read from 3 m). The operator must, in this order: see a new incident, judge it from a drone image, confirm or dismiss it, and follow the team until it is resolved. Everything else on the screen serves those four steps.

It replaces the stopgap `ml/demo/index.html` look (night-festival theme, glow). Same data and the same websocket; the look and the layout change, and a few data fields must be added (section 8).

## 2. Visual principles

- **Professional before festive.** The festival theme shows in two brand colours (pink and green) on a few elements and in the brand name, not in effects. No glow, no gradients, no animation except the pulse of an incident that waits for a decision.
- **Colour means something.** Red-orange, amber and grey are reserved for status. Pink and green are brand and selection only. Everything else is neutral.
- **Never colour alone.** Every status carries a word and an icon as well (colour-blind operators, projector colour shifts).
- **Data first.** Numbers are tabular, labels short, nothing decorative inside the map.

## 3. Palette (limited)

The values come from the festival's colours; no gradients, no glow. The festival's logo is never on screen.

| Token | Role | Value |
|---|---|---|
| `--bg` | page background: navy | `#0A1230` |
| `--surface` | panels, cards: a lighter navy | `#101A3D` |
| `--surface-2` | raised element inside a panel (tile header, card) | `#17234D` |
| `--border` | 1 px lines between surfaces | `#26355F` |
| `--text` | main text: white | `#F0F0F0` |
| `--text-muted` | secondary text, map outlines | `#A3ADCB` |
| `--pink` | brand: the "Fest" of the title, focus ring. **Never a status.** | `#EE43DF` |
| `--green` | brand: the "Pulse" of the title, the 2 px line under the top bar, the selected drone, the Live badge. **Never a status.** | `#74F84C` |
| `--critical` | critical incident, person down, failed connection: red-orange, apart from the pink | `#FF5A1F` |
| `--attention` | waits for a decision (detected), attention-level density | `#FFB020` |
| `--resolved` | resolved: neutral grey with ✓ | `#9AA3BA` |
| `--density` | density ramp: transparent at 1 /m², full pink at 4, near white (`#FFE4FA`) from 5 | `#EE43DF` |

Rules:
- Green is brand now, so resolved is a neutral grey with ✓, and critical is red-orange so it is never read as the brand pink.
- The brand colours must not be close to the status colours in hue: hence critical in red-orange, away from the pink.
- Contrast: `--text` on `--surface` at least 7:1, `--text-muted` on `--surface` at least 4.5:1 (check with the final colours).
- Map content: people dots in `--text`; outlines in `--text-muted`; density as a **smooth heat map in one hue (`--density`) that gets stronger with density**: pink cells blurred a little into each other, transparent at 1 /m², full pink at 4, near white from 5, opaque enough to read from 3 m. Legend: a colour bar marked 1 / 2 / 4 / 5+ people per m².

## 4. Type

- **One family:** Inter (SIL Open Font License), served from the repo, not from a CDN: the venue network is not trusted. Fallback `system-ui`. Tabular figures for every number (`font-variant-numeric: tabular-nums`).
- **Scale** (px, line height in brackets, all multiples of 8):

| Name | Size | Weight | Use |
|---|---|---|---|
| display | 32 (40) | 600 | clock, drop countdown |
| title | 24 (32) | 600 | incident type on the selected card |
| heading | 20 (24) | 600 | incident type on queue cards, panel titles |
| body | 16 (24) | 400 / 600 | text, buttons |
| label | 14 (16) | 600, uppercase, +4 % tracking | section labels, chips |
| caption | 14 (16) | 400 | metadata (ids, sources, coordinates) |

Nothing below 14 px: it would not read on the projector.

## 5. Spacing and shape

- **8 px grid.** Spacing 8, 16, 24, 32. Panel padding 16. Gap between panels 16. Page margin 16.
- Radius 8 for panels, cards and buttons; 4 for chips. Borders 1 px `--border`. No shadows: depth comes from `--surface` / `--surface-2`.
- Buttons 40 px high (touch and mouse), primary action filled, secondary outlined.

## 6. Layout (1920 x 1080)

```
+--------------------------------------------------------------------------------------+
| TOP BAR 64: brand | clock | stage context: stage, phase, drop in 22 s, BPM, risk | conn |
+-------------------+----------------------------------------------+-------------------+
| DRONE STRIP 336   | MAP (centre, fills the rest)                 | INCIDENT QUEUE 448 |
| one live tile per | zones, stage, fences, exits, people,         | detected first,    |
| drone, 16:9,      | density, incidents, teams and routes         | then active,       |
| scrolls if > 4    |                                              | closed collapsed   |
+-------------------+----------------------------------------------+-------------------+
```

### 6.1 Top bar: context of the stage
Left: "FestPulse" ("Fest" in `--pink`, "Pulse" in `--green`) and "Control" in white. Then the festival clock (display). Then the stage context for the zone in view: stage name, phase (build-up, drop, breakdown), **drop countdown** (display), BPM, and moshpit risk as a status chip (amber "Elevated", red "Maximum"). Right: **either** a SIMULATION chip (neutral, outlined) when the source is synthetic, **or** the connection chip ("● Live" in `--green`) when it is live, never both; "Offline" in `--critical` whenever the connection drops. Then the sound toggle. Under the bar, a 2 px `--green` line. At 1366 x 768 the side columns narrow and BPM, perception time and the sound label hide.

### 6.2 Drone strip: one live panel per drone
- One tile per drone sensor, in the order of `config/sensors.yaml`; fixed cameras are not in the strip (they appear as sources on incident cards).
- Tile: 302 x 170 image from `/frame/<sensor>`, **cropped automatically to the part with people**: the 16:9 region around all current boxes plus a margin, eased between frames, never smaller than 25 % of the frame. Boxes drawn on top so they are visible at that zoom: people as 1.5 px `--text` outlines, `person_down` and the incident's person as 3 px `--critical` boxes.
- A **thermal** drone is shown in greys (no false colour).
- Header row on `--surface-2`: drone name ("Drone T1"), modality ("RGB" / "Thermal"), and on the right **fps** (measured, last 5 s) and **latency** (now minus the frame's timestamp, in ms).
- States: live (normal), **stale** (no frame for more than 3 s: image dimmed, "No signal · 12 s" in `--attention`), **selected** (2 px `--green` border; the map highlights that drone's footprint).
- A drone that sees an open incident gets a small status chip on its tile ("1 incident").

### 6.3 Map (centre)
- North up, metres, scale bar instead of a grid. **Zooms tightly on the crowd and the stage** with a small margin (teams outside are pinned to the edge); does not zoom to the whole site.
- Layers, bottom to top: zone outlines and names (`--text-muted`), density heat map, stage and fences, exits (labelled squares), people dots, team routes (1 px dashed `--text-muted`), team bases (outlined squares with a role letter; **the ETA sits in the team's label, "Medic M2 · 28 s"**, not alone on the line), incidents.
- Incident marker: detected = amber ring, pulsing, with "!" icon; confirmed = 4 px red ring with the person visible inside; resolved markers leave the map.
- Labels sit on `--surface` plates and move out of each other's way.

### 6.4 Incident queue (right)
- Order: **detected** (awaits the operator) first, oldest first; then active by level; closed ones collapsed under "Closed (3)".
- Card, top to bottom:
  1. status chip (icon + word: "⚠ Detected", "● Confirmed", "✓ Resolved") and level chip ("Critical"), age ("1 min 12 s ago");
  2. incident type (heading) and place in words ("main-front · 12 m in front of the sound tower");
  3. **drone crop at detection**: a 128 x 128 crop **zoomed on the person** (the box plus a small margin, at least 32 px of source, so a small person is shown about 4x), from the frame that raised it, with a **4 px `--critical` box**; caption "Drone T1 · 23:31:04";
  4. sources (sensors) and how it was raised ("two sources" / "persistence");
  5. responder and ETA ("Medic M2 · 28 s");
  6. actions: **Confirm** (filled) and **Dismiss** (outlined) while detected; **Resolve** after.
- A new detected incident also shows a red banner under the top bar with the same Confirm action, and a sound.

## 7. Behaviour that stays as today
The operator confirms, the system never does. Commands go over the same websocket (`confirm`, `dismiss`, `resolve`). Sound only after the first click (browser rule).

## 8. Data the screen needs that the server does not send yet
| Need | Today | Change (in `ml/scripts/run_pipeline.py` / `ml/demo/server.py`) |
|---|---|---|
| every drone's frame, not only the first camera | `cameras[]` has all sensors, the page shows one | none on the server; the page draws one tile per drone |
| fps per sensor | only a global `perception_ms_p50` | count frames per sensor over the last 5 s |
| latency per sensor | – | `now - frame ts` when the snapshot is built |
| drone display names, modality | sensor ids only | read `config/sensors.yaml` (`drone`, `modality`) |
| crop at detection | – | keep the frame of the candidate that raised the incident; serve `/crop/<incident_id>` (JPEG, box drawn) |
| place in words | coordinates | nearest landmark text, as central's routing does (architecture §6.4 item 7) |
| zone outlines | – | `config/site.yaml` zones, in `site.static()` |

## 9. Decisions (S, 12 Dec 2026)
1. Colours: the festival's pink, green, white and navy (section 3); status colours stay apart from the brand ones.
2. Drone strip: left column.
3. Fixed cameras: incident sources only, no tiles.
4. Crop: 128 px in the queue, zoomed on the person.
5. The old screen stays reachable at `/classic` until the new one has run a full rehearsal.

## 10. Done when
- The screen uses only the tokens of section 3 and the scale of section 4; no glow, gradient or decorative animation.
- Status is always colour + icon + word.
- One tile per drone with live frame, boxes, name, fps and latency; a stale drone is visible as such.
- Each incident card shows the drone crop from the moment of detection.
- Readable at 3 m on the projector (checked in the room or with a 1920x1080 capture viewed at 50 %).
- `ml/tests/test_control_demo.py` passes; the websocket messages are unchanged apart from the added fields.
