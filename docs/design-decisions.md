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
   - Each camera or drone runs a small model that sends **data** (detections, ground positions, candidate events with confidence), not video. Video is sent only on request.
   - The central system fuses sources on a shared ground map and confirms an event when two sources see it or when it persists over time. The central system also proposes drone missions.
5. **Actions follow the festival's procedures:** open a gate, PA announcement, pause the show, send stewards. The AI does not invent actions.
6. **Prioritization against alarm fatigue.** Alerts have three levels: critical, attention, info. We measure false alarms per hour.
7. **Night is mandatory,** because that is when crowd control is lost. Simulation and training include night, stage lights, lasers, strobes, stage smoke and a simulated thermal mode.
8. **Testing rule:** every "smart" component is compared with a simple rule and kept only if it beats it.
 
## 4. The simulator (Unity) = "reality"
- **The world:** a festival inspired by **Beach, Please!** (the beach at Costinești, stages, entrances, bars, fences, the FOH/sound tower), without official logos.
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
- **Music:** each stage has a music timeline (tracks, build-ups, drops), and people react: they jump, open moshpits, push forward. See section 9.
- **Closed loop in the demo:** the medic avatar follows in the game the route received on the phone and reaches the person.
- **The demo runs on two laptops:** simulator + edge on one, the control app on the other.
 
## 5. Sensors
- **Fixed cameras:** poles, the sound tower, entrances.
- **Tethered drones:** powered from the ground, they stay up for hours at ~50–70 m, day and night (with thermal). Already used at festivals: at Tomorrowland 2023, two drones for 3 days, for 80,000 people. They act as "fixed cameras in the air".
- **Free-flying drones:** patrol, incident verification, and a light beacon above the patient. Batteries last 20–40 minutes, so they rotate and are replaced automatically.
 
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
- So the app engine is a separate choice from the simulator engine.
 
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
 
## 8. Events to detect
| Event | Method | ML? |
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
- **Scientific basis to verify before the pitch:** Silverberg et al. (2013) on collective motion in mosh pits.
 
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
1. **Attention level** for the zones in front of the stage (normal / elevated / maximum), a few seconds before the drop.
2. **Preventive positioning:** the drone moves closer and stewards are notified before a drop or a "wall of death" call.
3. **Context for the moshpit classifier:** a pit opening right after a drop is expected. **Context never suppresses incident signals**: a fallen person, asymmetric aggression and flight from a point trigger an alert at any time.
4. **Flow forecast:** the surge toward the stage before the headliner and the mass exit after the end.
 
**Method:** a rule first (audio energy and onsets + timecode), then ML only if it beats the rule. Lesson from the hook test: the rule "loudest 15 seconds" caught the chorus in 60% of cases, the "smart" detector in 36%.
 
**In the simulator:** each stage has its music timeline, and people react to drops. The control app shows a panel per stage: waveform, "drop in 8 s", attention level.
 
**Risk:** a drop does not mean danger. Context changes priority and interpretation; it does not suppress alerts.
 
## 10. ML strategy
1. Start from models pretrained on real images (YOLO on COCO) and fine-tune them on synthetic frames from the game, including night and thermal mode.
2. Test on game scenarios not seen in training (other cameras, night, another area) and on a few real images (VisDrone), to know how well it transfers to reality.
3. Compare with simple rules for density, restricted-zone intrusion and audio.
4. **Compute budget (decided 11 Dec): small models at the edge, heavy reasoning in the center.**
   - **Edge = a compute box of the Jetson Orin Nano / NX class** (on the drone or at its ground station; on a fixed camera, next to it). It runs only a small detector (nano/small class, a few million parameters), plus tracking and optionally light pose, exported to TensorRT in FP16/INT8, at a fixed input size. Heavy tiling is avoided on the edge.
   - **Center = a server GPU.** It runs the temporal models (fallen person over time, fight, normal vs. incident moshpit) on **tracks and keypoints** sent by the edge, not on video. When a candidate needs it, the center asks for a short clip from that camera.
   - **Optional:** a large "teacher" model trained in the center and distilled into the small edge "student".
   - **Measured, not claimed:** for each edge model we report parameters, GFLOPs and ms/frame. Without real Jetson hardware, we limit the edge process on the laptop and state the published Jetson figures as a reference, labelled as such.
5. **The boundary between the two of us:** the teammate delivers Python modules with fixed inputs and outputs; Andrei wraps them in the edge and central services.
 
## 11. Mandatory demo moments
- The living world at night: the crowd, drones on patrol, the cameras.
- The stage panel: "drop in 8 s", and the drone repositions. A normal moshpit, no alarm.
- An incident in the pit (fallen person) → alert → the medic's phone vibrates → the route avoids the crowd → the drone hovers above as a beacon → the medic avatar reaches the person.
- The live error against ground truth and the incident's audit log.
 
## 12. Still open
1. The exact demo script (2–3 minutes): order of events, which screens appear, which role we show at each step.
2. The training-data format and the MQTT messages: topics and schemas.
3. How to simulate thermal mode in Unity.
4. How to produce audio in the simulator: licensed real tracks or generated music, plus the drop timeline.
5. Which Unity crowd packages to use (free vs paid).
6. Fallback if the fight model is not ready in time: a motion rule, presented openly.
7. Density thresholds and their source.
8. The exact edge budget: target fps per camera, the maximum model size, and where a free-flying drone's compute sits (onboard vs. ground station, which depends on the video link).
9. **Engine: Unity vs Unreal — settle first.** Checked 11 Dec:
   - Both have working Claude Code bridges. Unity: MCP for Unity (CoplayDev, free, MIT, actively released in 2026). Unreal: Epic's own Unreal MCP built into the editor, plus community servers that can create and wire Blueprints. So "Claude can't edit Blueprints" is no longer a strong argument.
   - Crowds: Unreal has a built-in crowd framework (Mass, shown in City Sample), but forum reports show it is hard to set up and slow with full skeletal characters; City Sample also uses baked vertex animation. Unity needs us to build the same technique (VAT) ourselves.
   - Synthetic data: Unity Perception exists (open source) but its docs target 2021–2022 editors; current maintenance not confirmed. CARLA and AirSim are Unreal-based.
   - Still favouring Unity: C# scripts, a lighter editor, one tool to learn for both the simulator and the apps (the apps never read the simulator, so they may use a different engine). Favouring Unreal: realism out of the box (night lighting for sim-to-real) and an official MCP. Android build effort in Unreal: not verified.
 