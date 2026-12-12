# FestPulse – Design Decisions
 
Updated 11 Dec 2026. This file holds **all product and design decisions** agreed so far, plus the questions still open. Phases, skills and tools live in `docs/plan.md`, not here.
 
---
 
## 1. Context
- **Hackathon:** HACKSTAGE. Build day 12 Dec (HALO Events, Bucharest, 24h); demo and awards 13 Dec. From 11 Dec, 12:00, we have more than 48h of work.
- **Code written before the event:** the site says code is written during the hackathon, but Selly announced that projects may be worked on beforehand. Keep a clean commit history.
- **Category:** Live & Festivals. **Name:** FestPulse. Registration is submitted, with a 561-character text about AI early warning for crowd safety.
- **Team (2 people):**
  - **teammate:** everything ML (synthetic data, training, edge and central models, evaluation);
  - **Andrei:** everything else (Unity simulator, apps, infrastructure, orchestration, integration).
  - **Work split (decided 11 Dec):** the work is halved. The teammate takes ML plus more (candidates: the stage-context audio rule and the rule baselines for density, fight and intrusion); the exact split is made in Phase 3 (tickets). Andrei must always be able to step into the teammate's tasks if he gets stuck or runs out of time, so those tasks stay in Python, documented, with tests.
- **Resources:** Andrei has never used Unity. He has an RTX 4070 and is getting an Android phone. The teammate trains on Colab or Kaggle.
 
## 2. What the product is
An **orchestrator of drones and cameras** (fixed cameras, tethered drones, free-flying drones) for festival safety. It **anonymously detects safety incidents in the crowd**, coordinates response teams through separate role-based apps, and tracks each incident until it is resolved.
 
**Customer:** the festival organizer, who is legally responsible for crowd safety (Romanian Law 60/1991: the organizer's own order-keeping arrangements).
 
**Why now:** the Gendarmerie already flies drones at Beach, Please! and UNTOLD (2025–2026), but people watch the footage.
 
**Differentiation from existing UK solutions:**
- drone orchestration;
- role-based apps;
- stage awareness (section 9);
- training on simulation, which allows rare incidents that are impossible to film in reality.
 
## 3. Fixed principles
1. **Anonymous.** No face recognition and no identification of people. We detect **what is happening**, not **who it is**. We talk about "safety incidents", not "suspicious people".
2. **Personal data.** Video is kept only for confirmed incidents, with a deletion deadline. The festival would run a GDPR data protection impact assessment (DPIA). Every action is written to an audit log.
3. **A human decides.** The AI proposes, the operator confirms. When a drone leaves its approved route, the pilot approves.
4. **Edge + central.**
   - Each camera or drone runs a small model that sends **data** (detections, ground positions, candidates with confidence), not video. Video is sent only on request.
   - The central system fuses sources on a shared ground map and confirms an incident when two sources see it or when it persists over time. The central system also proposes drone missions.
   - Terms (detection, candidate, incident, alert, stage cue) are defined in `CONTEXT.md`.
5. **Actions follow the festival's procedures:** open a gate, PA announcement, pause the show, send stewards. The AI does not invent actions.
6. **Prioritization against alarm fatigue.** Alerts have three levels: critical, attention, info. We measure false alarms per hour.
7. **Night is mandatory,** because that is when crowd control is lost. Simulation and training include night, stage lights, lasers, strobes, stage smoke and a simulated thermal mode.
8. **Testing rule:** every "smart" component is compared with a simple rule and kept only if it beats it.
 
## 4. The simulator (Unity) = "reality"
- **Engine (decided 11 Dec): Unity 6 LTS.** See `docs/adr/0001-unity-over-unreal.md`. Realism for the ML comes from the training recipe (synthetic frames mixed with real data, domain randomization, realistic people models), not from the engine.
- **Unity version (decided 11 Dec, Phase 2): Unity 6.3 LTS (6000.3.30f1)** for the simulator and the apps, chosen over the newer 6.7 LTS for package stability (MCP for Unity, the VAT baking tool, MQTTnet). Both people use the same version.
- **Realism check (Fri 11 Dec, evening):** the first frame rendered by the simulator goes through a pretrained `yolo11n`. If recall is poor, we change the characters and the randomization, not the engine.
- **Assets and packages are free (decided 11 Dec).** We pay only if no free solution exists.
- **Render pipeline (decided 11 Dec): HDRP for the simulator** (physical lights, volumetric fog for stage smoke and light beams at night). HDRP does not build for Android, so the apps live in a separate URP project. See `docs/adr/0003-hdrp-simulator-urp-apps.md`.
- **The world:** a festival inspired by **Beach, Please!** (the NIBIRU site in Costinești: stages, entrances, bars, fences, the FOH/sound tower), without official logos. **Despite the name, the festival grounds are a field of bare earth, not sand; no part of the perimeter is on the beach or by the sea (corrected 12 Dec).**
- **The whole festival is modelled (decided 11 Dec),** not only the main stage: all stages, the food court, bars, entrances. Drones patrol and sensors detect across the whole site.
- **Site reference (checked 11 Dec):**
  - The festival is held at **NIBIRU**, an events resort in Costinești, on the Black Sea shore. **Beach, Please! 2026 ran 5 days, 8–12 July;** after it, the same site runs as the NIBIRU resort until the end of summer, with a slightly different layout. **We model only the Beach, Please! layout,** not the NIBIRU season.
  - **Second reference:** NIBIRU's own interactive map (nibiru.net/en/map, on an OpenStreetMap base) lists ~180 points with coordinates: 2 access gates, Nibiru Arena (43.9635, 28.6430), the Nibiru Central Stage (43.9650, 28.6462), medical points, WC, bars, 2 car parks. It shows the NIBIRU season, so it is used only for permanent structures that also appear on the Beach, Please! map.
  - **Footprint:** the "Nibiru" venue outline in OpenStreetMap (way 1366545872) measures **20.4 ha, about 710 × 580 m**, which matches the ~21 ha in the InfoCons 2026 guide. OpenStreetMap data is ODbL: we credit it.
  - **Zones:** the official 2026 festival map (on beach-please.ro, camping page) shows the layout but is an unlabelled illustration. Official news names 3 stages: the main Beach, Please! stage, The Essence, and the NIBIRU Arena. Golden Circle is right in front of the main stage, with raised VIP platforms beside it. Camping is next to the main entrance, ~200 m from the gates, across from the car park.
  - **Crowd:** the 2025 edition had a simultaneous peak of ~155,000 people (organizers, via InfoCons). We do not simulate that many; crowd size stays a parameter.
  - No zonal urban plan (PUZ) for the site was found online.
  - **NIBIRU Arena is part of Beach, Please! (decided 11 Dec).** It is the festival's third stage (DJ sets, ~20:00 to ~04:00; Euronews timetable for 8 July 2026) and the stage at the south-centre of the grounds, marked "A" on NIBIRU's own 2026 map (corrected 12 Dec: the large dark building near the sea is a different venue, Hype Play). The Beach, Please! main stage stands on the lawn with the planets, south-west. The Essence is placed at NIBIRU's Central Stage, north-east: an assumption, not confirmed. Attractions of the NIBIRU season (amusement park, planet museum, Space Theater, possibly the Central Stage) are left out unless they appear on the Beach, Please! map.
- **How faithful the copy is (decided 11 Dec).** Sources, in order: the OpenStreetMap outline, the official 2026 festival map for zones, and NIBIRU map coordinates only for permanent structures that the festival map also shows.
  - **Faithful:** the terrain outline; the positions of stages, gates, bars, medical points and WC; fences, the road, the railway and the car park. These matter for calibration, routes, density and drone orchestration.
  - **Approximate:** buildings as simple shapes (stage, tent, stand, hall), with good stage lighting at night.
  - **Left out:** logos, sponsor and vendor names (principle: no official logos).
  - **Visual detail goes where the demo cameras look:** the main stage and the pit.
- **Crowd across the whole site (decided 11 Dec):** a cheap simulation for the whole crowd (e.g. ~20,000 agents, a parameter): positions and flows between stages following the schedule, bar queues, the exit wave after the headliner. Detailed VAT rendering only where an active camera looks; elsewhere dots or minimal LOD. The system only sees through cameras, so what no camera sees need not be drawn well.
- **Rendered camera budget (decided 11 Dec):** ~30 rendered frames per second in total, shared adaptively. The camera or drone near an incident gets 5 fps; the others rotate at 1–2 fps. Unrendered cameras never get detections from ground truth. In the real product each camera has its own edge box and this limit does not exist; we say so openly. Phase 7 measures the exact budget.
- **Scenarios take a zone as a parameter (decided 11 Dec),** and data mode samples all zones. The demo keeps its main-stage moshpit scenario; if time allows, it adds 5 s of a density alert at an entrance, to show the whole site is covered.
- **Drone bases (decided 11 Dec):** 2 charging bases behind the stages, in zones closed to the public: one near the main stage, one near the other large stage. The tethered drone sits next to the main stage's sound tower.
- **The system does not see the simulator's ground truth,** only what the cameras send. The simulator sends rendered frames plus each camera's position and orientation, for pixel → ground calibration.
- **Demo bonus:** since we know the ground truth, we show the live error, e.g. "person located 1.4 m from the true position".
- **Two modes:**
  1. **Data mode (ML):** short randomized scenes, run offline. It varies:
     - density, from sparse to 6–7 people/m²;
     - camera height, from 5 m (pole) to 120 m (drone);
     - day, night, lights, thermal, clothing;
     - events, including many normal moshpits.
 
     Labels are generated automatically: bounding boxes, ground position, event type.
  2. **Demo mode:** the festival map, ~3,000–5,000 detailed animated people near the main stage, the rest simulated cheaply (dots, flow), 4–6 live cameras at ~5 fps.
- **Scale:** we do not aim for 100,000 people. We pick what is best for the demo and for training. Crowd size is a parameter.
- **The large crowd** uses GPU animation with instancing (VAT). Unity's standard Animator cannot handle thousands of characters.
- **Crowd tooling (decided 11 Dec):**
  - **people:** Microsoft Rocketbox avatars (MIT, 115 avatars, 417 animations); Mixamo for any missing animation;
  - **baking** animations into textures: a free tool (`chenjd/render-crowd-of-animated-characters`, or `unitycoder/VertexAnimation`). The first `prototype` test checks that `chenjd` bakes correctly in Unity 6;
  - **the VAT shader is ours, written in Shader Graph,** because most free VAT shaders target the built-in pipeline or URP, and Shader Graph works in HDRP.
- **Crowd fallback (decided 11 Dec): checkpoint Sat 12 Dec, 12:00.** If VAT does not work by then: a few hundred people with the standard Animator in the area in front of the main stage (where the incident happens), and the rest as instanced static meshes or density dots. From a drone at 50–70 m it looks the same. Data mode never needs thousands of animated people: short scenes with a few hundred are enough.
- **Thermal mode (decided 11 Dec):** a separate "thermal" camera renders with override materials (an HDRP Custom Pass): people hot (white), ground and structures cold (dark grey), stage equipment and bars warm. Then grayscale, blur, noise and a low resolution (640×512, like a real thermal camera). Training mixes in real thermal data (HIT-UAV). A physically correct heat model is out of scope.
- **Music:** each stage has a music timeline (tracks, build-ups, drops), and people react: they jump, open moshpits, push forward. See section 9.
- **Closed loop in the demo:** the medic avatar follows in the game the route received on the phone and reaches the person.
- **The demo runs on one laptop (decided 11 Dec),** Andrei's (RTX 4070), because only one laptop connects to the projector and we do not want to depend on the venue's network. It runs the simulator, edge, central, the MQTT broker, Control and Field. The risk is the 8 GB of video memory shared by HDRP and the models; Phase 7 checks it. If it does not fit, central and the broker move to the teammate's laptop over a cable or hotspot, and the projector stays on Andrei's. Otherwise the teammate's laptop is the standby, with the backup video ready.
 
## 5. Sensors
- **Fixed cameras:** poles, the sound tower, entrances.
- **Tethered drones:** powered from the ground, they stay up for hours at ~50–70 m, day and night (with thermal). Already used at festivals: at Tomorrowland 2023, two drones for 3 days, for 80,000 people. They act as "fixed cameras in the air".
- **Free-flying drones:** patrol, incident verification, and a light beacon above the patient. Batteries last 20–40 minutes, so they rotate and are replaced automatically.
- **Main stage layout (decided 12 Dec):** every drone flies at 80 m with 2560×1440 cameras (about 28–32 px/m on the ground). Seven tethered drones look straight down and count, each zone on its own (1 over the Golden Circle, 6 over the general crowd); four free drones (2 per zone) look obliquely from fixed stops, 15 s each, at 5 fps only while still, to classify fights and moshpits and to give the second source. Positions: `sim/tools/place_drones.py`. The demo cameras stay as they are.
 
## 6. Drones and the pilot
- **Before the festival,** the pilot defines:
  - patrol routes and the approved flight volume;
  - tethered drone positions;
  - bases and charging points.
- **During the festival,** drones fly the approved routes on their own; the pilot only monitors.
- **Leaving the route** (sending a drone to an incident) is proposed by the central system and approved by the pilot with one tap.
- **Orchestration algorithms:**
  - split patrol zones;
  - the nearest free drone goes to an incident;
  - rotation on low battery;
  - **preventive positioning before a drop** (section 9).
- **Legal realism:** flying over crowds needs an authorization in the "specific" category. The central system never leaves the approved volume on its own.
 
## 7. Roles and apps
**Three programs (simulator, Control, Field):**
1. **The simulator.**
**The apps never read the simulator.** In the real product there is no simulator, so the apps must work the same way with real cameras:
- **Static layer:** the festival site map (terrain, stages, fences, gates, sound tower), known before the event from the site plan. In our case it is exported once from the simulator's world as a 3D/2D asset (e.g. glTF).
- **Live layer:** only what the central system sends over MQTT: estimated people positions and density, drones, cameras, alerts, incident states.
- So the app engine is a separate choice from the simulator engine. **Decided 11 Dec:** the apps are one Unity URP project in `apps/`, with two scenes: Control (desktop) and Field (Android). The simulator is a separate HDRP project in `sim/`.
 
2. **FestPulse Control (desktop):** the world reconstructed from what the system **believes**, Tesla-style (dots, density, drones, cameras with their view cones, alerts). Click a camera to see its frame with detections drawn on top.
3. **FestPulse Field (Android):** role-based login.
 
| Role | Where they work | What they see |
|---|---|---|
| Control room (safety coordinator) | desktop | everything; confirms and dispatches teams; audit log |
| Drone pilot | desktop or tablet | the fleet, routes, batteries; approves deviations |
| Festival medics | phone | medical incidents received: pin, uncertainty circle, landmarks ("10 m right of the sound tower"), a route that avoids dense areas, the beacon drone; handover to SMURD (public emergency service) |
| Private security | phone | incidents in their sector (restricted zone, fight, pressure on fences) |
| Stewards | phone | crowding and redirection directions in their sector |
| ISU / fire service | phone | smoke, fire, evacuation |
| Lost-children team | phone | checking the zones the parent points to, **no automatic person search** |
| Beach, Please! staff (operations, gates, bars) | phone or tablet | aggregate data (crowding, queues) and actions ("open gate C") |
| Announcer | tablet | proposed announcement texts |
| Stage manager | tablet | the "critical risk, recommendation: pause show" button |
| Gendarmerie / Police | no live access | only incident packages escalated by the control room |
 
All roles may appear in the demo.
 
**Incident flow:** detected → confirmed → dispatched → acknowledged → en route → on scene → resolved (or handed over to SMURD / Gendarmerie), with a timer at each step.
 
**Field reality**
- Teams use radios; the app complements the radio with the pin and the route, it does not replace it.
- Mobile networks fail at festivals, so the system assumes a private network (Wi-Fi or private LTE). The edge sends small data.
- Components communicate over MQTT.
- Locations are given with landmarks, not only coordinates. Team routes avoid dense areas (density is a cost in pathfinding).
- **Alerts are scoped to zones (decided 11 Dec).** An incident in a zone reaches only the teams responsible for that zone. It goes further only when the zone's team asks for reinforcements. The escalation rules are an app decision, deferred (section 12).

**Central nodes (decided 11 Dec)**
- **The demo has one central node.** One node is a single point of failure, so the product would run several regional central nodes, each owning some zones, with a neighbour taking over a zone when its node fails.
- **Phase 1 designs for that from the start:** MQTT topics and central state are partitioned by zone, so more regional nodes means more processes, not a rewrite. The pitch shows redundancy as a scaling step.

**Deployment and containers (decided 11 Dec)**
- Each edge node (one per camera or drone ground station), the central node and the MQTT broker run as **Docker containers**, as real Jetson deployments do.
- **In the demo: Docker Compose on the laptop.** One container per edge node with CPU and RAM limits that imitate a Jetson, plus central and the broker. This is also Phase 8's one-command startup.
- **YOLO inference goes through one shared GPU service on the laptop,** because a model loaded in each edge container plus HDRP does not fit in 8 GB of video memory. We say so openly: in the product, each edge box has its own GPU.
- **Kubernetes is the deployment story, in the pitch only:** KubeEdge (a central control plane with light agents on edge nodes, built for unstable links) rolls out a new model version to the fleet. Jetson firmware and OS (L4T) updates are separate from containers.
- **Stretch in Phase 8, only if time is left:** a local k3d cluster with a live rollout of a new model version to the edge nodes. Edge containers need no GPU (they call the shared inference service, which can run outside the cluster), so the GPU-in-Kubernetes setup on Windows is avoided. Estimate: 2–4 h.
- **The same images run under Compose and k3d (decided 11 Dec):** configuration comes from environment variables, with no Compose-only assumptions, so moving to k3d costs time, not a rewrite.
- **Where things run on the laptop:** Unity (simulator, Control, Field) runs directly on Windows. Containers are Linux containers, so Docker Desktop runs them in its own WSL2 virtual machine; that is also the only way Docker Desktop gives containers the NVIDIA GPU. VirtualBox is not used: it cannot pass the GPU to a VM for CUDA.
- See `docs/adr/0004-edge-nodes-as-containers.md`.
 
## 8. Incident types to detect
| Incident type | Method | ML? |
|---|---|---|
| Restricted-zone intrusion | person detection + polygon rule | no |
| Critical density / beginning of a crush | counting + calibration + threshold + flow | partly (counting in dense crowds) |
| Fallen / motionless person | posture or "person lying" class + persistence over time | **yes** |
| **Fight** | frame sequences (motion + posture) | **yes**, the hardest |
| (optional) Smoke / fire | pretrained model | yes |
 
**Critical requirement: normal moshpit ≠ moshpit with an incident.**
- **A normal moshpit:**
  - starts with the drop, which the central system knows from audio (section 9);
  - has circular or radial, symmetric, repeating motion;
  - whoever falls gets up quickly.
- **Incident signals:**
  - a person down for more than N seconds while motion continues around them;
  - asymmetric aggression (one against several, chasing, repeated blows);
  - outward flight from a point, not cyclic motion;
  - a ring of people waving for help.
- **Data:** many normal moshpits as hard negatives, plus moshpits with incidents.
- **Main metric:** false alarms on normal moshpits.
- **Simulated fight and moshpit, wave 2 of training data (decided 12 Dec):** two-person fight with shoves, blows, hit reactions and a knock-down, bystanders backing off; normal pits of two kinds, chaotic and circle pit, with short falls; incident pits where the victim stays down. Neighbours become animated agents, falls use clips only (no ragdoll), dataset only (the live demo keeps keys B/M). Design: `docs/wave2-fight-moshpit.md`.
- **Scientific basis to verify before the pitch:** Silverberg et al. (2013) on collective motion in mosh pits.

**Density thresholds (decided 11 Dec)**
- Measured per cell of the ground map. All values are parameters.
  - **info:** ≥ 2 people/m²;
  - **attention:** ≥ 4 people/m²;
  - **critical:** ≥ 5 people/m² sustained for N seconds, or ≥ 4 people/m² with turbulent or counter-flow motion.
- **Source:** G. Keith Still. Flow rises with density only up to a critical density of 2–3 people/m². The Cambridge event density scale, built on his images, has stewards watch zones at ~4 people/m² and puts 10 people/m² at "no movement, crush risk". The 5 people/m² critical value is **our choice**, presented as such, not as a standard. Fruin's levels of service are not used: they come from pedestrian streets, and Still shows events exceed them.

**Fight fallback (decided 11 Dec)**
- **The rule:** asymmetric motion on tracks. High motion energy concentrated on 2–4 tracks that is not cyclic (unlike a moshpit), plus outward flight from a point.
- **Deadline: gate G3 in `docs/plan.md`** (first set to Sat 12 Dec, 18:00; moved in Phase 3 because the tickets came later). If the fight model does not beat this rule on unseen scenarios by then, the demo uses the rule and presents it openly as a rule.
 
## 9. Stage awareness (stage audio) – decided 11 Dec
**Andrei's idea:** the central system is connected to the sound of each stage and knows when maximum attention is needed.
 
**Sources, none with personal data**
- The line output from the stage mixer (FOH): **music only**, no microphones in the crowd.
- The stage schedule and show timecode from production: who is playing, when the set starts and ends.
- The artist's microphone (MC): **keyword** spotting ("open the pit", "wall of death", "jump"), no recording.
- We do not use microphones that pick up audience conversations. At most the noise level (dB), which festivals measure anyway for noise limits.
 
**What it computes (each stage's context)**
- BPM and energy;
- build-up and drop, plus **time to drop**;
- set start and end (headliner, mass exit);
- the artist's calls to the crowd.
 
**How the central system uses it**
1. **Readiness level** for the zones in front of the stage (normal / elevated / maximum), a few seconds before the drop. Not called "attention": that word is reserved for the alert level.
2. **Preventive positioning:** the drone moves closer and stewards are notified before a drop or a "wall of death" call.
3. **Context for the moshpit classifier:** a pit opening right after a drop is expected. **Context never suppresses incident signals**: a fallen person, asymmetric aggression and flight from a point trigger an alert at any time.
4. **Flow forecast:** the surge toward the stage before the headliner and the mass exit after the end.
 
**Method:** a rule first (audio energy and onsets + timecode), then ML only if it beats the rule. Lesson from the hook test: the rule "loudest 15 seconds" caught the chorus in 60% of cases, the "smart" detector in 36%.
 
**In the simulator:** each stage has its music timeline, and people react to drops. The control app shows a panel per stage: waveform, "drop in 8 s", readiness level.

**Music source (decided 11 Dec):** 2–3 tracks under a free licence (CC-BY or royalty-free), with obvious drops. No licensed commercial tracks: a public demo cannot use them. Our audio rule (energy + onsets) produces the drop timeline, and we correct it by hand where it is wrong. The gap between the rule and the hand corrections becomes a metric for the pitch.
 
**Risk:** a drop does not mean danger. Context changes priority and interpretation; it does not suppress alerts.
 
## 10. ML strategy
1. Start from models pretrained on real images (YOLO on COCO) and fine-tune them on synthetic frames from the game, including night and thermal mode.
   - **Mix in real data (decided 11 Dec).** Training on synthetic data alone loses accuracy on real images (ViPeD, GTA V); synthetic pretraining plus real data narrows the gap (ViPeD, GCC). Real sets to mix in: VisDrone (including its night subset), and for thermal mode HIT-UAV or LLVIP.
   - The game's main value is **rare incidents** (fallen person, fight, moshpit with an incident) that cannot be filmed, not plain person detection.
2. Test on game scenarios not seen in training (other cameras, night, another area) and on a few real images (VisDrone), to know how well it transfers to reality.
3. Compare with simple rules for density, restricted-zone intrusion and audio.
4. **Compute budget (decided 11 Dec): small models at the edge, heavy reasoning in the center.**
   - **Edge = a compute box of the Jetson Orin Nano / NX class** (on the drone or at its ground station; on a fixed camera, next to it). It runs only a small detector (nano/small class, a few million parameters), plus tracking and optionally light pose, exported to TensorRT in FP16/INT8, at a fixed input size. Heavy tiling is avoided on the edge.
   - **Center = a server GPU.** It runs the temporal models (fallen person over time, fight, normal vs. incident moshpit) on **tracks and keypoints** sent by the edge, not on video. When a candidate needs it, the center asks for a short clip from that camera.
   - **Optional:** a large "teacher" model trained in the center and distilled into the small edge "student".
   - **Measured, not claimed:** for each edge model we report parameters, GFLOPs and ms/frame. Without real Jetson hardware, we limit the edge process on the laptop and state the published Jetson figures as a reference, labelled as such.
   - **Edge budget (decided 11 Dec):**
     - **target in the product:** 10 fps per camera, one nano/small detector under 10M parameters, 640 input. Published reference: YOLO11n with TensorRT FP16 runs at ~5 ms on Orin Nano in controlled benchmarks; users report 7–14 ms in practice;
     - **drone sensors, provisional (Phase 3):** 1280 input (or 2×2 tiling) instead of 640. G0 on VisDrone val: pretrained `yolo11n` finds 6.8% of people at 640 and 21.6% at 1280 (AP50 0.168 → 0.385) for 4× the GFLOPs (`docs/results.md`). Final after the VisDrone fine-tune is evaluated at both sizes;
     - **in the demo:** 5 fps per camera on the laptop;
     - **drone compute sits at the ground station,** for both free-flying and tethered drones. See `docs/adr/0002-drone-edge-compute-at-ground-station.md`.
5. **The boundary between the two of us:** the teammate delivers Python modules with fixed inputs and outputs; Andrei wraps them in the edge and central services.
 
## 11. Mandatory demo moments
- The living world at night: the crowd, drones on patrol, the cameras.
- The stage panel: "drop in 8 s", and the drone repositions. A normal moshpit, no alarm.
- An incident in the pit (fallen person) → alert → the medic's phone vibrates → the route avoids the crowd → the drone hovers above as a beacon → the medic avatar reaches the person.
- The live error against ground truth and the incident's audit log.

**Demo script (decided 11 Dec), ~2:30**
| Time | What is shown |
|---|---|
| 0:00–0:20 | The problem: the Gendarmerie has drones, but people watch the footage. The world at night: crowd, lasers, drones on patrol. If thermal mode works by Saturday, one camera switches to thermal for 5 s; otherwise it is cut. |
| 0:20–0:45 | Control: the world reconstructed from what the system **believes** (dots, density, camera cones). Click a camera → its frame with detections. The live error, e.g. "1.4 m". |
| 0:45–1:10 | The stage panel: "drop in 8 s" → readiness level **elevated** → the drone repositions. The drop → a normal moshpit opens → **0 alerts**. |
| 1:10–1:50 | A person falls in the pit → incident confirmed (two sources) → critical alert → the operator confirms → the pilot approves the drone's deviation with one tap → the medic's Field app vibrates → a route around the crowd → the beacon drone above → the medic avatar reaches the person. A timer on every state. |
| 1:50–2:10 | The incident's audit log. No faces, only data. |
| 2:10–2:30 | The real numbers: false alarms per hour on normal moshpits vs. the simple rule, detection on VisDrone at night, edge ms/frame. |

- **Incidents are triggered by scenarios** (see `CONTEXT.md`): a key in the simulator starts a scripted, repeatable scenario, like a QA test. We say so openly: "we trigger the incident in the world; the rest is the system, which only sees what the cameras see." The live error against ground truth is the proof.
- **Roles in the main flow:** the control room operator, the drone pilot and the medic. The other roles appear in a 3-second shot of the Field login's role picker.
- **Devices on one screen (decided 11 Dec).** No Android phone and no emulator: Unity does not support Android emulators, and Unity 6.5 drops the x86_64 Android target they need. Field (and any tablet role) also builds for Windows as a window with a phone or tablet shape; a vibration is a screen shake plus a sound. The Android APK is still built, as proof it is real.
- **Screen layout:** hotkeys switch between two views: the simulator full screen (0:00–0:20), then Control on the left and the Field phone window on the right for the rest. The closed loop (the medic reaching the person) is shown through the beacon drone's camera inside Control, which is a real sensor, so there is no need to switch back to the simulator.
- **Who presents:** Andrei presents and operates the laptop. The teammate takes the numbers segment (2:10–2:30), the anonymity part (no faces, only data: a property of the model) and the jury's questions on ML and sim-to-real.

**Pitch opening story (decided 11 Dec):** Astroworld, Houston, 5 Nov 2021, 20–30 seconds, told soberly, without blaming the artist. Facts checked:
- the set started at 21:02; the first 911 call about people in distress in the crowd came at 21:07;
- the show ended at 22:12, over an hour later (the mass casualty declaration is logged at 21:38 or 21:47, depending on the source);
- 10 people died (the youngest was 9), of compression asphyxia; the lead detective named overcrowding in front of the stage a key factor.

The framing is **"nobody had a shared, real-time picture of the crowd"**: the signal existed from the first 5 minutes but never reached, as a recommendation, the people who could stop the show. The stage manager's "critical risk, recommendation: pause show" is our answer. Sources: Houston Police timeline (ABC13), ABC News and GMA timelines.
 
## 12. Still open
**Consciously deferred**
- **Settled in Phase 1 (`docs/architecture.md`):** the MQTT topics and schemas (section 7), the training-data format (section 11, pending the teammate's confirmation of section 19), drones going to charge (section 9), and the shape of zone escalation (section 10).
- **To the apps (Phase 5.5–6): zone escalation details.** Auto-escalation on timers and how many neighbouring zones are asked.
- **To the orchestrator (Phase 5): charging parameters.** Reserve percentages, launch lead time and handover distance are parameters tuned in Phase 5.
