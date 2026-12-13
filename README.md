# FestPulse

**Early warning for crowd safety at festivals.** Drones watch the crowd, the system finds people who have fallen, dense spots and moshpits on a live map, and a human operator sends the nearest team.

Built for HACKSTAGE 2026 (Live & Festivals). Everything shown runs in a **Unity simulation**; it has not been tested at a real festival.

![Control screen: a fallen person detected in a live Unity run](docs/images/control-fallen.png)

A moshpit opening in the dense crowd shows as a `pit` outline, without raising an alarm:

![Control screen: a moshpit found as a gap in the dense crowd](docs/images/control-moshpit.png)

| The four drone cameras (night scene) | The alert on the team's phone page |
|---|---|
| <img src="docs/images/control-drones.png" alt="Drone views in the control screen" width="640"> | <img src="docs/images/field-alert.png" alt="Field page with the fallen person alert" width="230"> |

Screenshots of runs recorded in the Unity simulation, replayed through the demo server.

## How it works

```
Unity simulator ──► camera images and poses ──► perception ──► analyzers ──► incidents ──► Control screen
(stage, crowd,      (4 drones)                  (YOLO11,       (falls,        (human        and Field (phone)
 drones)                                         ground map)    density, pits)  confirms)
```

1. **See.** A detector finds people in each drone image; each box is projected onto the ground, so everyone is a point on the site map.
2. **Understand.** Analyzers look for a person lying down, critical density and holes that open in a dense crowd. The music track's drops are used as context for moshpit risk.
3. **Decide.** An alert appears on the Control screen with the place, a proposed team and its ETA. Nothing is dispatched until the operator confirms.
4. **Respond.** The team gets the incident on the Field page and reports: accepted, on the way, on scene, resolved. Every step goes to an audit log.

**Privacy by design:** no face recognition and no identification of people. The system detects *what is happening*, not *who it is*.

## What works today

| Capability | Status |
|---|---|
| Fallen person, live in Unity | Detected in about 8 s in our demo runs |
| People and density on the map | Working, from four drone cameras |
| Moshpit (gap in a dense crowd) | Working on the drone placed over the pit |
| Operator and team flow (confirm, accept, resolve) | Working |
| Fight detection | Synthetic scenario only, **not** on live Unity images |
| False alarms per hour | **Not measured yet** |

## Measured results

| What | Result | Data |
|---|---|---|
| Detector AP50 at 640, pretrained → fine-tuned (v0.1.0) | 0.168 → 0.502 | VisDrone val (real drone images) |
| Person recall from 65 m, 1280 input (v0.1.0) | 0.98 | One easy simulated scene, 30 people |
| Position on the map, median error | 0.19 m | Simulated |
| Music drops found | 3 of 4, 1 false | One track |

Full method and limits: [docs/results.md](docs/results.md). The live demo uses the later `fp-person-det` 0.2.0 (simulation and VisDrone), included at `ml/models/fp-person-det/0.2.0-g2f/weights.pt` (SHA-256 starts with `cc7c52c3`).

## Run it

**Requirements:** Windows, Unity **6000.3.30f1** (HDRP), Python **3.12**, an NVIDIA GPU (tested on an RTX 4070 Laptop, 8 GB).

### 1. Python

From the repository root, in PowerShell (take the CUDA `torch` command for your GPU from pytorch.org):

```powershell
py -3.12 -m venv ml\.venv
```

```powershell
ml\.venv\Scripts\python -m pip install torch torchvision
```

```powershell
ml\.venv\Scripts\python -m pip install -e contracts/python -e services/central -e "ml[yolo,demo]"
```

### 2. Unity assets

```powershell
python sim/tools/fetch_rocketbox.py
```

The two Mixamo clips (`X Bot@Falling Back Death`, `X Bot@Punching`, FBX for Unity, without skin) cannot be redistributed: download them from mixamo.com into `sim/Assets/ThirdParty/Mixamo/`.

Open `sim/` in Unity, then `Assets/FestPulse/Scenes/FestivalSite.unity`, and press **Play**. The scene writes a live recording to `sim/Recordings/live/`. To regenerate the scene from the site configuration, use **FestPulse > Build Site**.

### 3. Server

About 15 s after Play:

```powershell
ml\.venv\Scripts\python ml/demo/server.py --live sim\Recordings\live\episodes\ep-live --site sim/demo/site_festival.yaml --weights ml\models\fp-person-det\0.2.0-g2f\weights.pt --max-det 8000 --analyzers "lying-persistence@1,density-threshold@1,hole-events@1" --motion-kinds drone --host 0.0.0.0 --audit $env:TEMP\fp-audit.jsonl
```

Restart the server after every new Play.

| Open | Where |
|---|---|
| Control screen | http://localhost:8765/ |
| Field page (team phone, same Wi-Fi) | `http://<laptop-ip>:8765/field` |

`--host 0.0.0.0` exposes the demo, which has **no authentication**, to the local network. Use it only on a network you trust, or drop the option.

Without Unity, a synthetic scenario (pit, fall, fight, density):

```powershell
ml\.venv\Scripts\python ml/demo/server.py --demo --loop
```

### Keys in the Unity Game view

| Key | Action |
|---|---|
| **F** | A person falls |
| **M** | Start or stop the moshpit |
| **1** – **8** | Camera views |
| Arrows, **R** / **V**, **Z** / **X** | Fly drone T1: move, climb or descend, turn |
| **9** / **0** | Send drone T1 over the pit / back to its post |

## Repository

| Path | Contents |
|---|---|
| `sim/` | Unity simulator: site, crowd, drones, scenarios, live recording |
| `ml/` | `festpulse_ml`: perception, analyzers, evaluation, demo server |
| `services/central/` | Incident fusion and incident flow |
| `apps/field-web/` | Field page for response teams |
| `contracts/` | Shared message and data contracts |
| `config/` | Site, sensors, teams, procedures, music cues |
| `docs/` | [Architecture](docs/architecture.md), [design decisions](docs/design-decisions.md), [results](docs/results.md) |

The architecture documents describe the target system (MQTT, edge nodes, Unity apps). The demo runs a smaller slice of it: one Python process and two web pages.

## Known limits

- Simulation only; performance on real festival footage is unmeasured.
- Drones hold still while they send images; a moving camera raised false alarms in testing.
- The server processes a limited number of dense images per second, so the simulator sends them at low rates. Drone T2 sends pictures only and adds no people to the map.
- The ambulance in Unity is a scripted animation; it does not follow the Control screen.

## Credits and third-party terms

- [Ultralytics YOLO11](https://github.com/ultralytics/ultralytics), AGPL-3.0.
- [VisDrone](https://github.com/VisDrone/VisDrone-Dataset) dataset, for academic and non-commercial use; the weights trained on it follow that restriction.
- [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) avatars, MIT.
- Animations from Adobe Mixamo, under Adobe's terms.
- Site geometry based on OpenStreetMap, © OpenStreetMap contributors, ODbL.
- Montserrat font, SIL Open Font License.
- Demo music: "Techno Festival Vol. 2" by Sascha Ende, CC BY 4.0.

FestPulse is inspired by the layout of a Romanian festival and is **not affiliated with or endorsed by** its organizers. This repository has no license yet; all rights reserved by its authors.
