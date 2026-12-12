# FestPulse – Architecture and Contracts

Phase 1 output, written 11 Dec 2026. Product decisions live in `docs/design-decisions.md`; terms are defined in `CONTEXT.md`; this file says **how the pieces fit and what they exchange**. Section numbers like "DD §7" point to the decisions doc.

**Goal of this document:** Andrei (A) and Solomon (S), the teammate, can work separately without blocking each other. Everything in sections 7, 11 and 12 is the **v1 contract**: change it only through the process in section 13.

---

## 1. Requirements recap

**Functional**
- Turn camera and drone video into anonymous detections, tracks and candidates at the edge; send data, not video (DD §3.4).
- Fuse sources on one ground map per zone: density, people dots, coverage, activity (normal moshpit).
- Raise incidents from two sources or persistence; run the incident flow with timers, alerts scoped to zones and roles, recommended actions from the festival's procedures, and an audit log.
- Stage context per stage: time to drop, readiness level, flow forecast.
- Drone orchestration: patrol, missions with pilot approval, battery rotation, preventive positioning.
- Control (desktop) and Field (Android/Windows) apps that read only the festival system, never the simulator.
- Simulator data mode: labelled training data for S.

**Non-functional**
- Demo on one laptop (RTX 4070, 8 GB VRAM, 32 GB RAM), offline, no venue network (DD §4).
- Rendered camera budget ~30 frames/s in total, 5 fps per active camera (DD §4).
- Incident raised within a few seconds of its persistence window; an operator action reaches the phone in under 1 s.
- Partitioned by zone from day one, so more regional central nodes means more processes, not a rewrite (DD §7).
- Same container images under Compose and k3d, configured by environment variables (DD §7).

**Constraints**
- Two people, ~48 h, first time in Unity. ML code is Python, documented and tested, so A can step in (DD §1).
- Every "smart" component has a rule twin with the same interface and is kept only if it beats it (DD §3.8).

---

## 2. System overview

```
 Windows host                                    Docker Desktop (WSL2 VM, Linux containers)
┌──────────────────────────────┐               ┌──────────────────────────────────────────────────────┐
│ SIMULATOR  (Unity HDRP, sim/) │               │                                                      │
│  world, crowd, music, drones, │  dev/cam/*/frame (JPEG + pose)                                       │
│  scenarios, ground truth      ├──────────────►│  EDGE NODE  ×1 per sensor ──HTTP──► INFERENCE (GPU)  │
│  plays the devices: cameras,  │◄── dev/cam/*/rate                │                    shared, laptop │
│  drone ground stations, stage │               │     │ fp/z/{zone}/sensor/{id}/tracks|candidates      │
│  timecode, phone GPS          │               │     ▼                                                │
│                               │  dev/stage/*/timecode            CENTRAL NODE (zones: all in demo)   │
│                               ├──────────────►│  STAGE CONTEXT ─fp/stage/*─► fusion, ground map,     │
│                               │               │                              incidents, routing,     │
│                               │ dev/drone/*/telemetry            audit, evidence store               │
│                               ├──────────────►│  ORCHESTRATOR ◄─fp/z/*/mission/request──┘            │
│                               │◄─dev/drone/*/cmd                                                      │
│                               │               │  MQTT BROKER (Mosquitto)  — everything goes through it│
│                               │ sim/truth/*   │  TRUTH COMPARE (demo-only) ─► demo/error             │
│                               ├──────────────►│                                                      │
└──────────────────────────────┘               └──────────────────────────────────────────────────────┘
┌──────────────────────────────┐                        ▲  fp/#  (apps read and command only fp/)
│ CONTROL (Unity URP, apps/)   │◄───────────────────────┤
│ FIELD   (Unity URP, apps/)   │◄───────────────────────┘  + dev/phone/{team}/gps (stands for the phone's GPS chip)
└──────────────────────────────┘
```

Every arrow is an MQTT topic on one broker, except edge → inference (HTTP, laptop-only shortcut, ADR-0004) and edge → central evidence upload (HTTP).

| Component | Owner | Tech | Runs | Instances (demo) |
|---|---|---|---|---|
| Simulator | A | Unity 6 HDRP, C# | Windows | 1 |
| Edge node | A (wraps S's models) | Python 3.11 | container | 1 per sensor (~7) |
| Inference service | A (serves S's weights) | Python, Ultralytics, CUDA | container with GPU | 1 |
| Central node | A (hosts S's analyzers) | Python 3.11 | container | 1 (owns all zones) |
| Stage context | A (uses S's cue files) | Python 3.11 | container | 1 |
| Orchestrator | A | Python 3.11 | container | 1 |
| MQTT broker | A | Mosquitto 2.x | container | 1 |
| Control, Field | A | Unity 6 URP, C#, UI Toolkit | Windows (+ Field APK) | 1 + 1–2 windows |
| Truth compare | A | Python | container, `demo` profile | 1 |
| ML modules | S | Python package `festpulse_ml` | inside edge, central, eval notebooks | — |

**Unity MQTT client: MQTTnet 4.3.7** (netstandard2.1), vendored as a DLL in `sim/Assets/Plugins/MQTTnet/` and copied into `apps/`. MQTTnet 5.x targets only net8.0/net10.0 and does not load on Unity 6.3's Mono runtime. Verified in Phase 2 by an edit-mode round-trip test (`sim/Assets/Tests/EditMode/MqttSmokeTests.cs`); still unchecked: against Mosquitto, and in an IL2CPP Android build (may need a `link.xml`).

---

## 3. Repository layout and ownership

```
sim/          Unity HDRP simulator                                  A
apps/         Unity URP project: Control and Field scenes            A
services/     Python services: edge/ central/ stagectx/ orchestrator/
              inference/ tools/ (record, replay, truth_compare,
              fake publishers)                                       A
ml/           festpulse_ml package, training configs, notebooks     S
contracts/    shared v1 contract                                    A + S (section 13)
  python/fp_contracts/   messages.py (Pydantic), ml.py (dataclasses + Protocols)
  examples/              one golden JSON per message kind
  dataset-sample/        one tiny episode in the training-data format
config/       site.yaml, sensors.yaml, teams.yaml, procedures.yaml,
              schedule.yaml, cues/<track>.json                      A (cues: S)
deploy/       compose.yaml, mosquitto/ (conf, acl, passwd), k3d/    A
docs/
```

Dependency rule: `services/` imports `fp_contracts` and `festpulse_ml`; `festpulse_ml` imports only `fp_contracts`, numpy, torch and friends. **ML code never touches MQTT, HTTP or files other than its weights.**

---

## 4. Conventions

**Site frame.** One local metric frame for the whole site: `x` east, `y` north, `z` up, in metres. Origin is a fixed WGS84 point written in `config/site.yaml` (`geo_origin`), chosen in Phase 4 near the south-west corner of the OSM venue outline. Ground positions are `[x, y]`. Unity is left-handed Y-up, so the simulator converts `site = (unity.x, unity.z, unity.y)`; this conversion lives in one C# helper and nowhere else.

**Camera model.** Pinhole, no distortion. Intrinsics `fx, fy, cx, cy` in pixels. Camera axes follow OpenCV: `x` right, `y` down, `z` forward. `pose` is the camera-to-site transform: `position` `[x, y, z]` and `rotation` quaternion `[qx, qy, qz, qw]`. The same convention is used in MQTT frames and in training labels.

**Time.** `ts` is Unix epoch **milliseconds**, UTC, wall clock (one laptop, one clock). Training data uses `t` in seconds from the episode start. Durations are seconds (`_s` suffix).

**IDs.** Lower-case slugs for static things: zones `main-front`, sensors `cam-foh-1`, `drone-t1-rgb`, drones `drone-f2`, teams `medic-2`, stages `main`. ULIDs with a prefix for dynamic things: `inc-01JF…`, `cand-…`, `mis-…`, `clip-…`, `alrt-…`. Track IDs are integers local to one sensor and one edge process; they are never linked across sensors (anonymity).

**Encoding.** JSON, UTF-8, `snake_case`. Positions rounded to 0.01 m, confidences to 0.01. Binary frames use the frame envelope in section 7.4. Every JSON payload has `"v": 1` (schema version) and `"ts"`. Consumers ignore unknown fields, so adding a field is not a breaking change.

**Units.** Metres, seconds, people/m², percent for battery, frames/s.

---

## 5. Static site configuration

The static layer is known before the event from the site plan (DD §7). One source, read by the simulator, the services and the apps.

- `config/site.yaml`
  - `geo_origin`, `bounds`, `ground_cell_m: 2.0`
  - `zones`: id, name, polygon, `adjacent` zone ids, `stage` (if it is a stage front), `owner_node`
  - `restricted_areas`: id, zone, polygon (backstage, drone bases, FOH tower base): input to the intrusion rule
  - `walkable`: obstacles as polygons (fences, buildings) for team routing
  - `fences`: id, kind (`perimeter` | `barrier`), `points` as a polyline in the site frame (a closed fence repeats its first point): the outer fence and the barrier in front of each stage, drawn by the control screen
  - `landmarks`: id, name, point, `facing` heading in degrees (the direction "right" and "left" are measured from, normally toward the nearest stage)
  - `stages`: id, name, position, `front_zones`
  - `flight`: `volume` (polygon + `alt_min_m`, `alt_max_m`), `bases` (id, point, pads), `tether_points`, `patrol_routes` (per patrol drone: `zone`, `dwell_s` and `stops` of `position`, `heading_deg`, `pitch_deg`, flown as a loop; its camera records only while hovering at a stop), `sector_plans` (for k = 1…N active patrol drones, which routes each flies), `standby_points` (per stage, pre-approved by the pilot)
- `config/sensors.yaml`: sensor id, kind (`fixed`, `tethered`, `free`), modality (`rgb`, `thermal`), drone id if any, mount pose for fixed cameras, detector model, default fps. The main stage drones (tethered `drone-c*` for counting, free `drone-p*` for patrol) and `flight.tether_points` / `patrol_routes` are generated by `sim/tools/place_drones.py`.
- `config/teams.yaml`: team id, role, zones, display name.
- `config/procedures.yaml`: per incident type and level, the recommended actions (action id, target role, text template), e.g. `pause_show → stage_manager`, `pa_announcement → announcer`, `open_gate → staff`. The AI never proposes an action that is not here (DD §3.5).
- `config/schedule.yaml` and `config/cues/<track_id>.json`: stage sets and per-track cue timelines (section 6.5).
- `apps/` also loads a glTF of the site exported once from the simulator's world (visual only; logic uses `site.yaml`).

---

## 6. Components

### 6.1 Simulator (`sim/`)

The simulator is "reality". Besides the world, it **plays the hardware and the people**, and talks only through the device namespace `dev/` and the simulator namespace `sim/`:

| It plays | Real-world counterpart | Topic |
|---|---|---|
| Cameras (RGB, thermal) | camera → edge box cable or drone video link | publishes `dev/cam/{sensor}/frame`, reads `dev/cam/{sensor}/rate` |
| Drone flight controllers and ground stations | MAVLink bridge | publishes `dev/drone/{drone}/telemetry`, reads `dev/drone/{drone}/cmd` |
| Stage production | show timecode feed | publishes `dev/stage/{stage}/timecode` |
| Phones' GPS chips | Android location | publishes `dev/phone/{team}/gps` |
| The medic who reads the phone | a human | reads `fp/team/{team}/dispatch` and walks the avatar along the route |

- **Render scheduler.** Honours each camera's requested rate (`dev/cam/{sensor}/rate`) within a global cap (`FP_SIM_RENDER_BUDGET_FPS`, default 30). Over budget, it scales the lowest-priority cameras down. The system asks for rates (section 6.4); the simulator never uses ground truth to decide which camera to render.
- **Scenarios** start from keys and publish their ground truth on `sim/truth/scenario` (start, end, true victim position). `sim/truth/people` publishes true positions at 2 Hz. Only the demo-only truth compare reads `sim/` (section 6.8); broker ACLs enforce it.
- **Data mode** runs offline and writes files (section 11), no MQTT.

### 6.2 Edge node (`services/edge`)

One container per sensor (`FP_SENSOR_ID`). Pipeline per received frame:

```
FrameSource ─► Detector ─► Tracker ─► Projector ─► [PoseEstimator] ─► SensorWindow buffer ─► edge-hosted analyzers (2 Hz)
 (MQTT demo,    (Remote:     (ByteTrack)  (pixel→ground,    (optional,            (last window_s seconds)      │
  RTSP product)  inference    track ids    ground_sigma,     near cameras)                                       ▼
                 service;     local to     zone split)                                           publish tracks per zone,
                 Local: TRT)  sensor                                                            candidates, status; ring buffer
```

- **FrameSource** is an interface: `MqttFrameSource` in the demo, `RtspFrameSource` in the product.
- **Detector** is an interface (ADR-0004): `RemoteDetector` calls the inference service; `LocalDetector` loads TensorRT/Ultralytics on a Jetson. Edge code never assumes a GPU.
- **Projector.** Ray through the feet point (bottom-centre of the box; box centre when the camera pitch is steeper than 60° or the class is `person_down`) intersected with the ground plane `z = 0`. `ground_sigma` grows with distance and pixel footprint, plus 0.3 m for the feet-point error. Also computes the sensor's **footprint** (visible ground polygon), clipped per zone, for coverage.
- **Zone split.** Each track goes to the zone containing its ground position; the edge publishes one `tracks` message per zone its footprint touches. This is how partitioning by zone starts at the source.
- **Counting.** If `FP_COUNTER_MODEL` is set, the edge runs S's `CrowdCounter` on the frame and projects the density map into ground cells (`cell_counts`); otherwise central counts tracks. Counting by detection undercounts in exactly the critical regime (≥ 4 people/m², and tiny people seen from drones), so the counter is **required for drone sensors and dense zones**, not optional; counting tracks is its rule twin.
- **Input size** is per sensor (`FP_DETECTOR_IMGSZ`, default 640). Drone sensors may need 1280 or 2×2 tiling because people are a few pixels tall from 50–70 m (section 17); decided after the first realism test (section 19, point 7).
- **Analyzers hosted here** (`FP_EDGE_ANALYZERS`): cheap per-sensor rules, e.g. intrusion and lying persistence. Which analyzer runs at the edge or at the centre is configuration (section 12).
- **Ring buffer:** the last 30 s of received JPEGs in memory (~25 MB at 5 fps). Serves clip requests and live view leases. Video leaves the edge only on request.
- **Rate:** reads `fp/sensor/{sensor}/rate` from central and forwards it to its camera (`dev/cam/{sensor}/rate`).
- **Status:** `fp/sensor/{sensor}/status` every 2 s and as last will: fps in/out, inference ms p50/p95, track count, `ok | degraded | offline`.

### 6.3 Inference service (`services/inference`)

The laptop-only shared GPU (ADR-0004). Stateless HTTP:

| Endpoint | In | Out |
|---|---|---|
| `POST /v1/detect?model=fp-person-det@1.0.0&imgsz=640&tiles=1` | `image/jpeg` body (the edge forwards the frame bytes, no re-encode) | `{"model", "ms", "boxes": [{"x1","y1","x2","y2","conf","cls"}]}` |
| `POST /v1/pose?model=…` | multipart: image + boxes JSON | `{"model", "ms", "keypoints": [[[u,v,c]×17]…]}` |
| `GET /v1/models` | — | loaded models and their cards |
| `GET /healthz` | — | 200 when models are loaded |

Several model versions can be loaded at once, so a model rollout (Phase 8 stretch) is an edge environment change. `ms` is the model time alone, which is what we report as edge ms/frame (ADR-0004).

### 6.4 Central node (`services/central`)

Owns the zones in `FP_ZONES` (demo: all). All state is keyed by zone. Modules:

1. **Ingest** subscribes `fp/z/{zone}/sensor/+/tracks|candidates` for its zones and keeps a `SensorWindow` per (sensor, zone).
2. **Ground map** per zone, 1 Hz. Grid of 2 m cells. For each cell, the **best covering sensor** (smallest median `ground_sigma`) supplies its tracks or `cell_counts`; other sensors are ignored for that cell, so a person seen by two cameras is not counted twice and nobody is matched across cameras. Outputs: density (people/m², 3×3 smoothed for thresholds), coverage (cells no fresh sensor sees are unobserved), velocity field from track motion, fused people dots.
3. **Analyzers hosted here** (`FP_CENTRAL_ANALYZERS`): S's per-sensor temporal models (fallen person, fight, moshpit) on `SensorWindow`s at 2 Hz, and zone analyzers (critical density) on the ground-map history at 1 Hz. Their outputs are candidates attributed to the sensor (or `fusion` for zone analyzers) and activities.
4. **Fusion and raising.** A candidate raises an incident when:
   - **two sources:** a candidate of the same type from another sensor within `max(3 m, 2·σ_combined)` and 3 s; or
   - **persistence:** the same sensor keeps producing it for `persist_s` (type-specific). Analyzers that already require the signal over time (fallen person, fight, critical density) get `persist_s` = 1 s, so time is not counted twice and a single-source incident is not delayed; frame-level rules (intrusion) get 2 s.
   A new candidate within 5 m of an open incident of the same type attaches to it as a source instead of raising a new one. **Stage context never blocks raising** for fallen person, fight and flight from a point (DD §9.3); it is an input only to the moshpit analyzer and can only raise a level.
   - "Keeps producing" means the same sensor and type, within 5 m, with pauses of at most 2.5 s.
   - The incident's location is that of the source with the smallest `sigma_m` among those reporting in the last 3 s. The incident is republished on a new source, a level or state change, or a move of more than 1 m.
   - After an incident closes, candidates of the same type within 5 m are ignored for 60 s and audited once.
   - A `critical_density` candidate with `evidence.level` ≥ 3 is critical, 2 is attention (as `density-threshold` reports it).
5. **Incident manager.** State machine, levels, timers, assignments, recommended actions from `procedures.yaml`, alerts per zone and role (section 7.6), escalation (section 10). Publishes the retained incident state.
6. **Rate requests.** Sets `fp/sensor/{sensor}/rate`: 5 fps for sensors with an open candidate, open incident in their footprint, or a live view lease; 1–2 fps otherwise. The simulator's budget does the rest.
7. **Routing.** A* on the 2 m grid over `walkable`, cost `1 + α·density`, cells above 5 people/m² impassable except the goal. Recomputed every 5 s while a team is en route and republished on `fp/team/{team}/dispatch`. Landmark text: nearest landmark within 60 m, "`{d}` m {left of | right of | in front of | behind} `{landmark}`" relative to the landmark's `facing`.
8. **Evidence store.** `PUT /evidence/{clip_id}` from edges into a volume; each clip has `delete_after`. A sweeper deletes expired clips. Clips of dismissed incidents are deleted at once.
9. **Audit log.** Append-only JSONL per node, each entry `{seq, ts, actor, action, incident_id, data, prev_hash, hash}` (SHA-256 chain, tamper-evident). Every state change, command, approval, alert, clip created/viewed/deleted. Exposed read-only on `GET /audit?incident_id=…` for Control.

### 6.5 Stage context (`services/stagectx`)

- **Offline (S's candidate task):** a `CueDetector` rule (energy + onsets) produces `config/cues/<track_id>.rule.json`; we hand-correct it into `<track_id>.json`. The gap between the two is the pitch metric (DD §9).
- **Live:** reads `dev/stage/{stage}/timecode` (track id, position) and the cue file; computes BPM, energy (from the precomputed curve), time to drop, time since drop, set start/end, artist calls (calls are cues of type `call` in the timeline; live keyword spotting is product-only).
- **Readiness rule** (parameters): `maximum` if time to drop ≤ 5 s, a `call` cue in the last 10 s, or the first 30 s after a drop; `elevated` if time to drop ≤ 15 s, a build-up is running, or a headliner set starts/ends within 5 min; else `normal`.
- Publishes `fp/stage/{stage}/context` (2 Hz, retained) and `fp/stage/{stage}/cue` (on each cue). The Control stage panel draws the waveform from the cue file's energy curve.

Live analysis of unknown audio (DJ sets) is the product path, behind the same `CueDetector` interface; not built for the demo.

### 6.6 Orchestrator (`services/orchestrator`)

One per site (product: an active/standby pair recovering from retained state). Never commands a position outside `flight.volume`.

- **Patrol:** with k free patrol drones, use `sector_plans[k]`. Pre-approved, no pilot tap.
- **Preventive positioning:** when a stage's readiness becomes `elevated`, the nearest patrol drone moves to that stage's standby point (pre-approved), its sector goes to `sector_plans[k−1]`; it returns after 60 s of `normal`.
- **Missions from central** (`fp/z/{zone}/mission/request`, kinds `verify`, `beacon`): pick the nearest free drone whose battery covers the mission estimate plus reserve; plan a path inside the volume; publish the mission as `proposed`; the pilot approves with one tap (`fp/cmd/mission`); then command the drone.
- **Battery and handover:** section 9.
- Publishes `fp/drone/{drone}/state`, `fp/mission/{mission}`, `fp/coverage/patrol`.

### 6.7 Apps (`apps/`)

They read and write **only `fp/`**, plus Field's own GPS (`dev/phone/{team}/gps`, which stands for the phone's location chip; on Android a `LocationProvider` uses the real GPS instead).

- **Control (desktop):** subscribes `fp/#` (and `demo/error` for the clearly labelled demo overlay). World from `density`, `people`, `activity`, `drone/+/state`, sensor footprints from `status`; incident list and timeline; stage panels; pilot view (fleet, missions, approve). Camera click → live view lease (section 7.7). Commands on `fp/z/{zone}/cmd` and `fp/cmd/mission`.
- **Field (Android + Windows window):** login picks role and team (no real auth in the demo). Subscribes for its team's zones: `fp/z/{zone}/alert/{role}`, `fp/z/{zone}/incident/+`, `fp/team/{team}/dispatch`, and per role `fp/stage/+/context`, `fp/z/{zone}/density`, `fp/drone/+/state`. Publishes `fp/team/{team}/position` and commands. Vibration on Windows = screen shake + sound.

### 6.8 Demo-only tools (`services/tools`)

- **truth_compare:** matches `fp/z/+/people` to `sim/truth/people` (Hungarian, 3 m gate, observed cells only) and incident locations to `sim/truth/scenario`; publishes `demo/error` `{median_m, p90_m, matched, incident_errors: {inc_id: m}}`. Runs only under the Compose `demo` profile. Control works without it.
- **record / replay:** record any topics to JSONL (`{"topic", "ts", "payload"}` per line, binary payloads base64) and replay at 1× or faster. Lets A build central and apps before ML exists, and S test analyzers on real edge output.
- **fake publishers:** synthetic tracks, drones and stage context for app development.

---

## 7. MQTT contract (v1)

### 7.1 Namespaces

| Prefix | Meaning | Who may read |
|---|---|---|
| `dev/` | links to hardware (cameras, drone ground stations, stage timecode, phone GPS). In the demo the simulator plays them. | edge, orchestrator, stagectx, sim; Field only its own `dev/phone/{team}/gps` |
| `fp/` | the festival system | services, apps, sim (the medic avatar reads its dispatch) |
| `sim/` | simulator ground truth | truth_compare only |
| `demo/` | demo overlay | Control |

Broker: Mosquitto 2.x, one TCP listener on 1883, `max_packet_size` 2 MB, persistence on. Each client has a username; `deploy/mosquitto/acl` enforces the table above, so "the apps never read the simulator" is checked by the broker, not by discipline. Demo credentials are test values in `deploy/mosquitto/passwd`. Product: TLS with per-device certificates, same ACL shape.

### 7.2 Topic table

`{zone}`, `{sensor}`, `{stage}`, `{drone}`, `{team}`, `{role}` are IDs from `config/`. R = retained.

| Topic | From → To | QoS | R | Rate | Payload |
|---|---|---|---|---|---|
| `dev/cam/{sensor}/frame` | sim → edge | 0 | | per rendered frame | Frame (binary, 7.4) |
| `dev/cam/{sensor}/rate` | edge → sim | 1 | R | on change | `{"v","ts","fps"}` |
| `dev/drone/{drone}/telemetry` | sim → orchestrator | 0 | | 5 Hz | DroneTelemetry |
| `dev/drone/{drone}/cmd` | orchestrator → sim | 1 | | on demand | DroneCommand |
| `dev/stage/{stage}/timecode` | sim → stagectx | 0 | | 10 Hz | `{"v","ts","set_id","track_id","position_s","playing"}` |
| `dev/phone/{team}/gps` | sim → Field | 0 | | 1 Hz | `{"v","ts","ground":[x,y],"geo":[lat,lon],"accuracy_m"}` |
| `fp/z/{zone}/sensor/{sensor}/tracks` | edge → central | 0 | | per processed frame | FrameTracks |
| `fp/z/{zone}/sensor/{sensor}/candidates` | edge → central | 1 | | on event | Candidate |
| `fp/z/{zone}/density` | central → all | 0 | R | 1 Hz | DensityMap |
| `fp/z/{zone}/people` | central → Control | 0 | | 2 Hz | People |
| `fp/z/{zone}/activity` | central → Control | 0 | R | 1 Hz | Activity |
| `fp/z/{zone}/incident/{incident}` | central → all | 1 | R | on change | Incident |
| `fp/z/{zone}/alert/{role}` | central → role | 1 | | on event | Alert |
| `fp/z/{zone}/cmd` | apps → central | 1 | | on action | Command |
| `fp/z/{zone}/mission/request` | central → orchestrator | 1 | | on event | MissionRequest |
| `fp/z/{zone}/owner` | central | 1 | R | on change | `{"v","ts","node_id"}` |
| `fp/sensor/{sensor}/status` | edge | 1 | R | 2 s + last will | SensorStatus |
| `fp/sensor/{sensor}/rate` | central → edge | 1 | R | on change | `{"v","ts","fps","reason"}` |
| `fp/sensor/{sensor}/view/request` | app → edge | 1 | | every 5 s while open | `{"v","ts","client_id","lease_s":10,"fps":5}` |
| `fp/sensor/{sensor}/view` | edge → app | 0 | | ≤ 5 fps during a lease | Frame (binary, same envelope) |
| `fp/sensor/{sensor}/clip/request` | central → edge | 1 | | on event | `{"v","ts","clip_id","t_start","t_end","upload_url","purpose"}` |
| `fp/stage/{stage}/context` | stagectx → all | 0 | R | 2 Hz | StageContext |
| `fp/stage/{stage}/cue` | stagectx → all | 1 | | on cue | `{"v","ts","stage_id","type","label","track_id"}` |
| `fp/drone/{drone}/state` | orchestrator → all | 0 | R | 2 Hz | DroneState |
| `fp/mission/{mission}` | orchestrator → all | 1 | R | on change | Mission |
| `fp/cmd/mission` | pilot app → orchestrator | 1 | | on action | `{"v","ts","mission_id","decision":"approve"\|"reject","actor"}` |
| `fp/coverage/patrol` | orchestrator → all | 0 | R | on change | `{"v","ts","plan_k","assignments":{drone:[route ids]},"gaps":[zone ids]}` |
| `fp/team/{team}/dispatch` | central → Field, sim | 1 | R | on change, 5 s en route | Dispatch |
| `fp/team/{team}/position` | Field → central | 0 | | 1 Hz | `{"v","ts","ground":[x,y],"accuracy_m"}` |
| `fp/node/{node}/status` | every service | 1 | R | 5 s + last will | `{"v","ts","node_id","kind","state":"online"\|"offline","zones":[…]}` |
| `fp/client/{client}/error` | central → app | 1 | | on rejection | `{"v","ts","request_id","error"}` |
| `sim/truth/people` | sim → truth_compare | 0 | | 2 Hz | `{"v","ts","people":[[x,y],…]}` |
| `sim/truth/scenario` | sim → truth_compare | 1 | | on start/end | `{"v","ts","scenario","zone","phase":"start"\|"end","true_positions":[[x,y]]}` |
| `demo/error` | truth_compare → Control | 0 | R | 1 Hz | see 6.8 |

Resolved and dismissed incidents stay retained in their final state for 10 minutes, then central clears the retained message (empty payload); the audit log keeps the history.

### 7.3 Common objects

```jsonc
"actor":   {"role": "control", "team_id": null, "user": "op-1"}      // or {"role":"system"}
"location":{"ground": [312.40, 188.15], "sigma_m": 1.5,
            "geo": [43.96412, 28.64355],
            "landmark": "10 m right of FOH tower"}
```

Roles (IDs): `control`, `pilot`, `medic`, `security`, `steward`, `fire`, `lost_children`, `staff`, `announcer`, `stage_manager`. Incident types: `intrusion`, `critical_density`, `fallen_person`, `fight`, `smoke_fire`. Levels: `critical`, `attention`, `info`.

### 7.4 Frame (binary)

Used by `dev/cam/{sensor}/frame` and `fp/sensor/{sensor}/view`:

```
[uint32 big-endian: header length N][N bytes: UTF-8 JSON header][JPEG bytes]
```

```jsonc
{
  "v": 1, "ts": 1765564812345,
  "sensor_id": "cam-foh-1", "frame_id": 18234,
  "modality": "rgb",                       // "thermal": 8-bit grey JPEG, 640×512
  "width": 1280, "height": 720,
  "intrinsics": {"fx": 1108.5, "fy": 1108.5, "cx": 640.0, "cy": 360.0},
  "pose": {"position": [305.2, 140.8, 12.0], "rotation": [0.1, -0.68, 0.71, 0.12]},
  "detections": null                       // view only: the edge adds its boxes so Control can overlay them
}
```

For drones, `pose` changes every frame (in the product it comes from drone telemetry and gimbal angles).

### 7.5 Edge → central

**FrameTracks**
```jsonc
{
  "v": 1, "ts": 1765564812345, "sensor_id": "cam-foh-1", "zone": "main-front",
  "frame_id": 18234, "model": "fp-person-det@1.0.0",
  "camera_height_m": 12.0,
  "footprint": [[290.0, 150.0], [340.0, 150.0], [352.0, 210.0], [280.0, 210.0]],  // visible ground ∩ zone
  "tracks": [
    {"id": 412, "cls": "person", "conf": 0.83,
     "bbox": [611.0, 402.5, 634.0, 470.0],            // pixels, x1 y1 x2 y2
     "ground": [312.40, 188.15], "sigma_m": 0.9,
     "kp": null}                                       // or 17 × [u, v, conf], COCO order
  ],
  "cell_counts": null                                  // or [[i, j, count], …] when a counter model runs
}
```

**Candidate**
```jsonc
{
  "v": 1, "ts": 1765564818000, "candidate_id": "cand-01JF…",
  "sensor_id": "cam-foh-1", "zone": "main-front",
  "type": "fallen_person", "conf": 0.71,
  "ground": [312.4, 188.2], "sigma_m": 1.2,
  "track_ids": [412],
  "analyzer": "lying-persistence@1", "method": "rule",   // or "model"
  "evidence": {"down_for_s": 6.2, "motion_around": 0.8}
}
```

**SensorStatus**: `{"v","ts","sensor_id","state","fps_in","fps_out","infer_ms_p50","infer_ms_p95","tracks","model"}`.

### 7.6 Central → apps

**DensityMap**
```jsonc
{
  "v": 1, "ts": 1765564812000, "zone": "main-front",
  "origin": [280.0, 140.0], "cell_m": 2.0, "cols": 50, "rows": 30,
  "density": "<base64 uint8, row-major from origin, value = people/m² × 20, 255 = unobserved>",
  "level": "attention",                  // zone level: highest cell level, or null
  "max_density": 4.3, "people_estimate": 2810
}
```

**People** `{"v","ts","zone","points":[[x,y],…]}` with coordinates as decimetre integers to keep it small (5,000 dots ≈ 60 KB).

**Activity** `{"v","ts","zone","items":[{"kind":"moshpit","state":"normal"|"incident","conf","center":[x,y],"radius_m","sensor_id"}]}`.

**Incident** (retained)
```jsonc
{
  "v": 1, "ts": 1765564830000, "incident_id": "inc-01JF…", "zone": "main-front",
  "type": "fallen_person", "level": "critical",
  "state": "dispatched",
  "raised_by": "two_sources",            // or "persistence"
  "location": { /* 7.3 */ },
  "sources": [{"sensor_id": "cam-foh-1", "candidate_id": "cand-…", "conf": 0.71, "method": "rule"},
              {"sensor_id": "drone-t1-rgb", "candidate_id": "cand-…", "conf": 0.66, "method": "model"}],
  "context": {"stage_id": "main", "readiness": "maximum", "since_drop_s": 14.0},
  "timeline": [{"state": "detected", "ts": 1765564820000, "actor": {"role": "system"}},
               {"state": "confirmed", "ts": 1765564824000, "actor": {"role": "control", "user": "op-1"}},
               {"state": "dispatched", "ts": 1765564826000, "actor": {"role": "control", "user": "op-1"}}],
  "assignments": [{"team_id": "medic-2", "state": "dispatched", "eta_s": 75}],
  "actions": [{"action_id": "act-…", "kind": "pause_show", "role": "stage_manager",
               "text": "Critical risk at main-front. Recommendation: pause show.", "state": "proposed"}],
  "missions": ["mis-01JF…"],
  "escalation": null,                    // section 10
  "clips": [{"clip_id": "clip-…", "sensor_id": "cam-foh-1", "delete_after": 1768156830000}]
}
```

**Incident flow** (DD §7). `detected` means central raised it; `confirmed` means the operator confirmed it.

```
detected ──confirm──► confirmed ──dispatch──► dispatched ──ack──► acknowledged ──en_route──► en_route ──on_scene──► on_scene ──resolve──► resolved
    │                    │                                                                                              └──handover──► handed_over
    └──dismiss──► dismissed     (control may resolve or hand over from any state after confirmed)
```

| Command | Allowed actor | From state |
|---|---|---|
| `confirm`, `dismiss` | control | detected |
| `dispatch {team_id}` | control | confirmed and later (adds an assignment) |
| `ack`, `en_route`, `on_scene` | the assigned team | its assignment's previous state |
| `resolve`, `handover {to: "smurd"\|"gendarmerie"}` | assigned team, control | on_scene (team); any after confirmed (control) |
| `action_done {action_id}`, `action_declined` | the action's role | action proposed |
| `request_reinforcement {reason}` | assigned team, control | confirmed and later |
| `accept_reinforcement` | a team in an adjacent zone with the same role | escalation open |

Central sets `on_scene` itself when the assigned team's position is within 10 m of the incident (actor `system`); this closes the demo loop when the medic avatar arrives. The incident's `state` is its lead (first) assignment's state. **Command**: `{"v","ts","request_id","client_id","incident_id","cmd","args":{},"actor"}`. Invalid commands are answered on `fp/client/{client}/error`; valid ones show up as the new incident state.

Central marks only an `acknowledged` or `en_route` team `on_scene`. A `resolve` or `handover` by control or the lead team closes every assignment; a supporting team's closes only its own. Control names the role it wants in `request_reinforcement` `args.role` (default: the roles already assigned), and `accept_reinforcement` adds the assignment as `acknowledged`.

**Levels and who is alerted** (defaults, in `procedures.yaml`):

| Type | Level | At `detected` | After `confirmed` |
|---|---|---|---|
| fallen_person, fight, smoke_fire | critical | control | action roles; the team, at `dispatch` |
| critical_density ≥ 5 /m² sustained, or ≥ 4 with turbulence | critical | control | stewards and security of the zone; stage manager (pause show) |
| critical_density ≥ 4 /m² | attention | control | stewards of the zone |
| intrusion | attention | control | security of the zone |
| density ≥ 2 /m² | info | map only, no incident | — |

A density incident may rise from attention to critical; it never drops while open. Field teams get nothing before the operator confirms (DD §3.3): at `confirm` the zone's roles in the table and the roles that have an action are alerted, at `dispatch` the dispatched team's role. An alert not acknowledged within 60 s (no `confirm` or `dismiss` from control, no `ack` from a dispatched team) re-alerts control, every 60 s.

**Alert** `{"v","ts","alert_id","incident_id","zone","role","level","title","location","kind":"new"|"update"|"reinforcement"|"reminder"}`.

**Dispatch** (retained per team)
```jsonc
{
  "v": 1, "ts": 1765564826000, "team_id": "medic-2", "incident_id": "inc-01JF…",
  "target": { /* location */ },
  "route": [[250.0, 120.0], [262.0, 131.0], [301.0, 176.0], [312.4, 188.2]],   // ground polyline
  "route_geo": [[43.9638, 28.6421], …],
  "eta_s": 75, "beacon_drone": "drone-f2"
}
```
An empty retained payload means "no current dispatch".

### 7.7 Video on request

- **Live view:** the app publishes a view request every 5 s while the view is open; the edge streams `fp/sensor/{sensor}/view` with its boxes in the header until the lease lapses. The request is audited.
- **Clips:** when an incident is confirmed, central publishes a clip request (`t_start` = 10 s before `detected`, `t_end` = now + 10 s, capped by the ring buffer) to each source sensor; the edge uploads JPEGs zipped to `upload_url` (`PUT /evidence/{clip_id}`). Clips are kept only for confirmed incidents, until `delete_after` (default 30 days, a parameter); dismissed → deleted at once.
- A central analyzer that needs pixels may request a clip with `purpose: "analysis"`; that clip lives in memory only and is dropped after use.

### 7.8 Stage, drones, missions

**StageContext**
```jsonc
{"v": 1, "ts": 1765564810000, "stage_id": "main", "set_id": "main-sat-headliner",
 "track_id": "trk-drop-a", "position_s": 92.4, "bpm": 128, "energy": 0.72,
 "phase": "build_up",                       // "intro" | "build_up" | "drop" | "breakdown" | "break" | "off"
 "time_to_drop_s": 8.1, "since_drop_s": null,
 "readiness": "elevated", "front_zones": ["main-front", "main-golden"],
 "forecast": {"surge_to_stage": false, "mass_exit_in_s": null}}
```

**DroneTelemetry** (device) `{"v","ts","drone_id","position":[x,y,z],"heading_deg","speed_mps","battery_pct","state","tethered","beacon","camera_ok","last_cmd_id"}`; `state` ∈ `landed | charging | taking_off | flying | hovering | returning | landing | lost`.

**DroneCommand** (device) `{"v","ts","cmd_id","cmd","args"}`; `cmd` ∈ `takeoff | follow_path {path:[[x,y,z]…], speed_mps, loop} | goto {point, alt_m} | hover | beacon {on} | rtb | land`. The simulator's drone also has a failsafe: lost link for 10 s → hover, 30 s → `rtb`.

**DroneState** (system) = telemetry + `{"mode":"patrol"|"standby"|"mission"|"replacing"|"returning"|"charging"|"idle"|"lost","mission_id","sector_routes":[…],"bingo_pct","endurance_s"}`.

**MissionRequest** `{"v","ts","request_id","incident_id","zone","kind":"verify"|"beacon","target":[x,y],"priority":"critical"|"attention"}`.

**Mission**
```jsonc
{"v": 1, "ts": 1765564825000, "mission_id": "mis-01JF…", "kind": "beacon",
 "incident_id": "inc-01JF…", "zone": "main-front", "drone_id": "drone-f2",
 "target": [312.4, 188.2], "alt_m": 30,
 "path": [[200.0, 90.0, 40.0], [312.4, 188.2, 30.0]], "eta_s": 22,
 "needs_approval": true,
 "state": "proposed",                       // proposed | approved | rejected | active | done | aborted
 "approved_by": null, "replaces": null}
```
Kinds: `patrol`, `standby` (pre-approved, `needs_approval: false`), `verify`, `beacon` (approval needed), `replace` (section 9).

---

## 8. End-to-end flows

### 8.1 Fallen person in the pit (demo 1:10–1:50)

```
sim        edge(cam-foh-1)   edge(drone-t1-rgb)   central                      orchestrator          Control          Field(medic-2)
 │ person falls (scenario key)                                                                                          
 │─frame──►│ tracks (cls person_down) ──────────────►│ lying-persistence (edge) / fallen model (central)
 │─frame───────────────────►│ tracks ─────────────────►│ candidates from 2 sensors within 3 m, 3 s
 │         │                │                         │ raise inc (detected, critical) ── incident R, alert/control ─►│ alarm
 │         │                │                         │◄─────────────────────────────────────── cmd confirm ─────────│
 │         │◄── clip/request ┤◄── clip/request ────────│ mission/request (beacon) ──►│ mission proposed ───────────►│ pilot taps approve
 │         │── PUT evidence ──────────────────────────►│                             │◄───── cmd/mission approve ────│
 │◄──────────────────────────────────────────── dev/drone/f2/cmd follow_path, beacon on ─│
 │                                                   │◄──────────────────────────────── cmd dispatch medic-2 ─────────│
 │                                                   │── alert/medic + team/medic-2/dispatch (route) ─────────────────────────────►│ vibrates
 │◄── medic avatar reads team/medic-2/dispatch, walks the route                                                            │ ack, en_route
 │── dev/phone/medic-2/gps ────────────────────────────────────────────────────────────────────────────────────────────►│── team position ─► central
 │                                                   │ team within 10 m → on_scene (system); Control shows it through drone-f2's camera (live view)
```

### 8.2 Drop and a normal moshpit (0:45–1:10)

`dev/stage/main/timecode` → stagectx: `time_to_drop_s = 8`, readiness `elevated` → orchestrator moves the nearest patrol drone to `main`'s standby point (no tap), Field stewards show "drop in 8 s". Drop → crowd opens a pit → moshpit analyzer (with `since_drop_s` as context) outputs `activity: moshpit normal`; no fallen-person or fight candidate persists → **0 alerts**. Control shows the moshpit as "normal".

### 8.3 Density at an entrance (optional 5 s)

Edge tracks at `gate-main` → central ground map → critical-density zone analyzer at ≥ 4 /m² → incident attention → control confirms → stewards redirected; `open_gate` action to staff.

---

## 9. Drones going to charge (settles DD §12)

- **Bingo battery.** Each free-flying drone's `bingo_pct` = energy to fly back to its base at cruise speed + 20 % reserve. **Hard minimum** = energy to base + 10 %: at hard minimum it leaves, whatever it is doing.
- **Planned replacement.** When `time_to_bingo < launch_lead` (time for a charged drone to take off and reach the outgoing drone + 60 s), the orchestrator launches a charged drone from the nearest base with a `replace` mission. Handover happens when the replacement is within 15 m and its camera status is `ok`; then the outgoing drone returns and charges. Normal case: no coverage gap.
- **Incident drones first.** A `beacon` or `verify` drone never leaves before handover unless it hits hard minimum. Its replacement has priority over patrol replacements. For a beacon: the replacement turns its beacon on, then the outgoing one turns it off and leaves. A replacement inherits the original mission's pilot approval (same mission, new drone); the pilot is notified, not asked.
- **No charged drone available.** The orchestrator drops to `sector_plans[k−1]`; tethered drones and fixed cameras keep covering; `fp/coverage/patrol.gaps` lists zones left without patrol and Control shows them. If a beacon leaves without a replacement, the incident gets an `update` alert "beacon lost" to control and the team.
- **Tethered drones** do not rotate.
- **Demo:** battery drain and charge rates are parameters of the simulator (`FP_SIM_BATTERY_SPEEDUP`), so a rotation can be shown in a minute if we want it; the 2:30 script does not need it.

---

## 10. Zone escalation (minimal, settles the shape; UI in Phases 5.5–6)

- Alerts go to the zone's teams only (DD §7).
- A team on the incident, or control, sends `request_reinforcement`. Central sets `incident.escalation = {"state":"open","roles":[role],"zones":[adjacent zones],"requested_by", "ts"}` and sends a `reinforcement` alert to teams with the same role in **adjacent zones** (from `site.yaml`) and to control.
- The first team to `accept_reinforcement` is added as an assignment; others see the request closed. Control can dispatch any team anywhere at any time.
- Not decided, left to the apps phase: auto-escalation on timers, and how many neighbours are asked.

---

## 11. Training-data format (data mode → S)

**Principle:** the simulator exports a **rich, engine-neutral format**; S's converters derive YOLO, COCO-keypoints or density maps from it. The simulator never writes YOLO directly, so S can change training formats without touching Unity.

```
datasets/fp-synth-v{N}/
  manifest.json
  episodes/{episode_id}/
    episode.json
    cams/{sensor_id}/
      frames/{frame_idx:06d}.jpg        # RGB 1280×720 JPEG q90; thermal 640×512 8-bit PNG
      labels.jsonl                      # one line per frame
      masks/{frame_idx:06d}.png         # optional: uint16 instance ids (0 = background)
```

**manifest.json**
```jsonc
{"label_schema": 1, "dataset": "fp-synth-v1", "created": "2026-12-12T03:10:00Z",
 "sim_git_sha": "…", "generator_config": { /* the full randomization config */ },
 "classes": ["person", "person_down"],
 "keypoint_format": "coco17",
 "splits": {"train": ["ep-0001", …], "val": […], "test": […]},
 "test_holdout": {"zones": ["essence-front"], "time_of_day": ["night"], "camera_height_m": [[90, 120]]}}
```
Splits are by episode, never by frame. The test hold-out keeps zones, camera heights or lighting unseen in training (DD §10.2).

**episode.json**
```jsonc
{"episode_id": "ep-0042", "kind": "clip",        // "still": 1 frame per camera, many cameras; "clip": a sequence
 "seed": 91823, "zone": "main-front", "duration_s": 20.0, "fps": 10, "image_every": 5,
 "conditions": {"time_of_day": "night", "stage_lights": true, "lasers": true, "strobe": false,
                "smoke": 0.4, "density_target": 5.5, "clothing_variant": "summer"},
 "cameras": [{"sensor_id": "c0", "kind": "drone", "modality": "rgb", "width": 1280, "height": 720,
              "intrinsics": {"fx": …, "fy": …, "cx": …, "cy": …}, "height_m": 65.0, "static_pose": null}],
 "events": [
   {"type": "moshpit_normal", "t_start": 2.0, "t_end": 14.0, "center": [312, 188], "radius_m": 4.0, "person_ids": [17, 18, …]},
   {"type": "fallen_person", "t_start": 9.3, "t_end": 20.0, "person_ids": [23], "roles": {"23": "victim"}},
   {"type": "fight", "t_start": …, "person_ids": [5, 6, 7], "roles": {"5": "aggressor", "6": "victim", "7": "victim"}}
 ],
 "stage": {"stage_id": "main", "drop_times_s": [8.0]}}
```
Event types: `fallen_person`, `fight`, `moshpit_normal`, `moshpit_incident`, `intrusion`, `critical_density`, `flight_from_point`.

**labels.jsonl** (one line per frame per camera)
```jsonc
{"frame_idx": 93, "t": 9.3,
 "pose": {"position": [305.2, 140.8, 65.0], "rotation": [qx, qy, qz, qw]},   // section 4 conventions
 "people": [
   {"pid": 23,                                  // episode-local, same across cameras and frames (synthetic only)
    "bbox": [611.0, 402.5, 634.0, 470.0],       // pixels, x1 y1 x2 y2
    "bbox_source": "mask",                      // "mask": tight box of visible pixels; "bounds": projected mesh bounds
    "visible_frac": 0.62,
    "ground": [312.4, 188.2],                   // site frame, metres (pelvis projected to ground)
    "head": [622.0, 405.1],                     // pixels, for density-map targets
    "posture": "down",                          // "upright" | "sitting" | "down"
    "activity": "fallen",                       // idle | walking | dancing | jumping | moshing | fighting | fallen | fleeing | waving_for_help
    "kp": [[u, v, vis], …17]}                   // COCO-17, vis 0 = outside image, 1 = occluded, 2 = visible
 ]}
```
- People fully outside the image or with `visible_frac < 0.05` are left out.
- Detection class mapping for YOLO: `posture == "down"` → `person_down`, else `person`.
- Temporal models can train on `labels.jsonl` alone (ground positions, keypoints, activities over time), with noise added to imitate edge output; images are needed only for detectors and counters.
- **Labels every frame, images every Nth frame** in clip episodes (`image_every` in `episode.json`, default 5; a camera with its own rate, such as a counting drone at 0.5 fps, carries its own `image_every` in `cameras[]`, which wins; each `labels.jsonl` line has `"has_image": true|false`). Temporal models get 10 fps labels while the dataset stays several times smaller.
- `posture` keeps `sitting` separate from `down` even though v1 maps it to `person` for YOLO: sitting people are the main confuser for a fallen person, and S may switch to a one-class detector plus a posture classifier without new exports.
- **`bbox_source`:** v1 may ship `bounds` boxes while the instance-mask pass is built; S filters or corrects them. Visible-pixel boxes matter a lot in dense crowds; this is a known risk (section 17).
- **Delivery:** zipped per dataset version, uploaded as a private Kaggle dataset (`fp-synth-v{N}`) so Colab and Kaggle notebooks pull it. Rough size: 20,000 frames ≈ 4 GB.
- **`contracts/dataset-sample/`** holds one tiny episode (2 cameras, 20 frames) committed to the repo. A writes it by hand-made labels or from the first export; S writes loaders and converters against it before the simulator is ready.

---

## 12. Python interfaces between ML (S) and services (A)

All shared types live in `contracts/python/fp_contracts/ml.py`. S implements; A hosts.

```python
from dataclasses import dataclass
from enum import Enum
from typing import Protocol, Sequence
import numpy as np

class IncidentType(str, Enum):
    INTRUSION = "intrusion"; CRITICAL_DENSITY = "critical_density"
    FALLEN_PERSON = "fallen_person"; FIGHT = "fight"; SMOKE_FIRE = "smoke_fire"

@dataclass(frozen=True)
class Box:
    x1: float; y1: float; x2: float; y2: float    # pixels
    conf: float
    cls: str                                       # "person" | "person_down"

@dataclass(frozen=True)
class TrackObs:
    track_id: int
    box: Box
    ground: tuple[float, float] | None             # site frame, metres
    sigma_m: float
    keypoints: np.ndarray | None = None            # (17, 3): u, v, conf (COCO-17)

@dataclass(frozen=True)
class FrameObs:
    ts: float                                      # seconds since epoch
    frame_id: int
    tracks: Sequence[TrackObs]

@dataclass(frozen=True)
class SensorWindow:
    sensor_id: str
    zone_id: str
    modality: str                                  # "rgb" | "thermal"
    camera_height_m: float
    image_size: tuple[int, int]                    # (width, height)
    frames: Sequence[FrameObs]                     # oldest first, spans <= analyzer.window_s

@dataclass(frozen=True)
class GroundGrid:
    zone_id: str
    ts: float
    origin: tuple[float, float]
    cell_m: float
    density: np.ndarray                            # (rows, cols) float32 people/m², NaN = unobserved
    velocity: np.ndarray | None                    # (rows, cols, 2) m/s, NaN = unknown

@dataclass(frozen=True)
class StageContext:
    stage_id: str
    readiness: str                                 # "normal" | "elevated" | "maximum"
    phase: str
    time_to_drop_s: float | None
    since_drop_s: float | None
    energy: float                                  # 0..1
    bpm: float | None

@dataclass(frozen=True)
class CandidateOut:
    type: IncidentType
    conf: float                                    # 0..1, calibrated on val
    ground: tuple[float, float]
    sigma_m: float
    track_ids: tuple[int, ...]
    evidence: dict[str, float]

@dataclass(frozen=True)
class ActivityOut:
    kind: str                                      # "moshpit"
    state: str                                     # "normal" | "incident"
    conf: float
    center: tuple[float, float]
    radius_m: float

@dataclass(frozen=True)
class AnalysisOut:
    candidates: list[CandidateOut]
    activities: list[ActivityOut]

class SensorAnalyzer(Protocol):
    """One sensor's tracks over time -> candidates. Can be hosted at the edge or the centre."""
    name: str; version: str
    method: str                                    # "rule" | "model"
    incident_types: tuple[IncidentType, ...]
    window_s: float
    def analyze(self, window: SensorWindow, stage: StageContext | None) -> AnalysisOut: ...

class ZoneAnalyzer(Protocol):
    """A zone's ground map over time -> candidates (critical density, turbulence, counter-flow)."""
    name: str; version: str; method: str
    window_s: float
    def analyze(self, history: Sequence[GroundGrid], stage: StageContext | None) -> list[CandidateOut]: ...

class CrowdCounter(Protocol):
    name: str; version: str
    def density_map(self, image: np.ndarray) -> np.ndarray: ...   # (h, w) float32, sum = people count

@dataclass(frozen=True)
class Cue:
    t_s: float
    type: str                                      # "build_up" | "drop" | "breakdown" | "call"
    label: str = ""

@dataclass(frozen=True)
class TrackAnalysis:
    track_id: str; duration_s: float; bpm: float
    cues: list[Cue]
    energy: np.ndarray                             # one value per 0.1 s, 0..1

class CueDetector(Protocol):
    name: str; version: str
    def analyze_track(self, audio: np.ndarray, sample_rate: int) -> TrackAnalysis: ...
```

**Detectors and pose models** are not Python objects crossing the boundary: S delivers **Ultralytics-loadable weights plus a model card**, and A's inference service loads them. Card (`card.yaml`, next to the weights):
```yaml
name: fp-person-det
version: 1.0.0
kind: detector            # detector | pose | counter | sensor_analyzer | zone_analyzer | cue_detector
classes: [person, person_down]
imgsz: 640
params_m: 2.6
gflops: 6.5
ms_per_frame: {rtx4070_fp16: 3.1, jetson_orin_nano_published: 5.0}   # measured vs. labelled reference
trained_on: [fp-synth-v2, visdrone-2019-det]
metrics: {val_map50: 0.71, rule_twin: null}
```

**Rules for implementations**
- Pure and stateless between calls: all memory is in the window. Same input, same output. This makes tests, replay and failover trivial.
- **Robust to the frame rate.** Windows arrive at 1–5 fps with dropped frames (the render budget gives non-priority cameras 1–2 fps until central raises them). Use `FrameObs.ts`, never frame counts; train and evaluate on tracks resampled to 5 fps with random drops, not only on 10 fps labels.
- Keypoints are usable only from close cameras; from drones they are noise. Temporal models must still work when `keypoints` is `None`.
- No I/O except loading weights in the constructor. CPU by default; a GPU is optional and declared in the card.
- Under 50 ms per call on the laptop CPU for one window.
- Every model has a **rule twin** with the same Protocol (`ml/festpulse_ml/rules/`), e.g. `asym-motion@1` for fight, `lying-persistence@1` for fallen person, `density-threshold@1`, `audio-energy-onsets@1`. Selection is configuration.

**Registry and configuration**
```python
from festpulse_ml.registry import load
fight = load("fight-tcn@0.3")          # -> SensorAnalyzer; weights from ml/models/<name>/<version>/
```
```
FP_EDGE_ANALYZERS=intrusion-polygon@1,lying-persistence@1
FP_CENTRAL_ANALYZERS=fallen-person-tcn@0.2,asym-motion@1,moshpit-cls@0.1,density-threshold@1
```
Weights are git-ignored; `ml/models/<name>/<version>/` holds the card, and a script downloads weights from the Kaggle dataset or a GitHub release.

**Evaluation harness (S, `ml/festpulse_ml/eval/`)** builds `SensorWindow`s either from ground-truth labels (with edge-like noise) or from recorded edge output (section 6.8), runs analyzer and rule twin side by side, and reports per type: precision, recall, time to detect, and **false alarms per hour on `moshpit_normal` episodes**. These numbers go to `docs/results.md` (Phase 8).

---

## 13. Working in parallel

**S delivers**
| What | Format | Needed by A for |
|---|---|---|
| Rule twins of his own models: fallen person (`lying-persistence`), fight (`asym-motion`), moshpit (`cyclic-motion`). The baseline belongs to whoever owns the model, so "the model beats the rule" is a fair test. | `SensorAnalyzer` in `ml/festpulse_ml/rules/` | central end-to-end before any model |
| Crowd counter (required for drones and dense zones) | `CrowdCounter` + card | critical density |
| Audio cue rule | `CueDetector` + `config/cues/<track>.rule.json` | stage context |
| Detector weights + card | section 12 | inference service (until then: pretrained `yolo11n`, `person` only) |
| Temporal models | `SensorAnalyzer` + card | swap in by config |
| Converters and eval harness | `ml/festpulse_ml/` | numbers |

**A delivers**
| What | Format | Needed by S for |
|---|---|---|
| `contracts/` package and golden examples | section 3 | everything |
| `contracts/dataset-sample/` | section 11 | loaders and converters on day one |
| First real export `fp-synth-v1` (a few hundred people, day, 2–3 zones) | section 11 | detector fine-tuning |
| Recordings of edge output | record tool JSONL | analyzer tests on real tracks |
| Intrusion rule (`intrusion-polygon`) and density thresholds (`density-threshold`) | in `ml/festpulse_ml/rules/`, same Protocols, through a PR that S reviews (the one exception to folder ownership) | — (pure geometry and thresholds on A's ground map) |
| Realism test renders: one frame per drone height (50, 70, 120 m) and field of view | JPEG + labels | the small-person decision (section 19, point 7) |

**Stubs, so nobody waits:** A runs central against fake publishers and stub analyzers that return fixed candidates; S runs analyzers against the dataset sample and recordings. **Decided in Phase 3:** data mode ships in three exports (v0 stills, v1 fallen-person clips, v2 every event) interleaved with the simulator work instead of last; order in `docs/plan.md` Phase 4A.

**Contract change process**
- v1 is frozen when this document is merged.
- Additive change (a new optional field, a new topic): PR touching `contracts/`, the other person is told; consumers ignore unknown fields.
- Breaking change: bump `v` in that message, update the golden example, both people agree first.
- `contracts/` has a test that validates every file in `contracts/examples/` against the Pydantic models. Unity's C# mirrors of the messages are tested in edit mode against the same example files.

---

## 14. Deployment

`deploy/compose.yaml`:
```
services: mosquitto, inference (GPU: deploy.resources.reservations.devices nvidia), central, stagectx, orchestrator,
          edge-cam-foh-1, edge-cam-pole-2, edge-cam-gate-main, edge-drone-t1-rgb, edge-drone-t1-thermal,
          edge-drone-f1-rgb, edge-drone-f2-rgb      (one per sensor, generated from sensors.yaml)
          truth-compare                              (profile: demo)
edge limits: cpus 1.0, memory 1g   (Jetson-like; values tuned in Phase 7)
volumes: evidence, audit, mosquitto-data
ports to Windows: 1883 (MQTT), 8080 (central HTTP: evidence, audit)
```

**Environment variables** (the only configuration channel, so Compose and k3d use the same images):

| Variable | Used by | Example |
|---|---|---|
| `FP_MQTT_URL` | all | `mqtt://edge-cam-foh-1:pw@mosquitto:1883` |
| `FP_NODE_ID` | all | `central-1` |
| `FP_SITE_CONFIG` | all | `/config/site.yaml` (mounted; ConfigMap under k3d) |
| `FP_ZONES` | central | `*` or `main-front,main-golden` |
| `FP_SENSOR_ID` | edge | `cam-foh-1` |
| `FP_INFERENCE_URL` | edge | `http://inference:8000` (empty → `LocalDetector`) |
| `FP_DETECTOR_MODEL`, `FP_POSE_MODEL`, `FP_COUNTER_MODEL` | edge | `fp-person-det@1.0.0` |
| `FP_DETECTOR_IMGSZ`, `FP_DETECTOR_TILES` | edge | `640`, `1` (drone sensors may use `1280` or `2x2`) |
| `FP_EDGE_ANALYZERS`, `FP_CENTRAL_ANALYZERS` | edge, central | section 12 |
| `FP_EVIDENCE_URL` | edge | `http://central:8080/evidence` |
| `FP_LOG_LEVEL` | all | `info` |

Every service exposes `GET /healthz` (Kubernetes probes in k3d) and logs JSON to stdout. Unity programs read `FP_MQTT_URL` from a `config.json` next to the executable.

Windows side: simulator, Control and Field run natively and connect to `localhost:1883`.

---

## 15. Failure handling

| Failure | Detection | Behaviour |
|---|---|---|
| Edge loses frames | no frame for 3 s | status `degraded`; central marks its cells unobserved; Control greys the camera. Never invents detections. |
| Inference service down | HTTP errors | edge status `degraded`, retries with backoff; same as above |
| Edge or central process dies | MQTT last will on `status` | Control shows it; Compose restarts it |
| Central restarts | — | rebuilds open incidents from retained `fp/z/+/incident/+`, verifies against the audit log tail, resumes |
| Broker restarts | clients reconnect | persistent sessions (`clean_start=false`) for QoS 1 consumers; retained state survives (persistence on) |
| Field offline | — | QoS 1 alerts queue in its persistent session; the radio stays the primary channel (DD §7) |
| Drone link lost | no telemetry for 5 s | drone `lost`; pilot alert; simulator failsafe hovers then returns |
| Clip upload fails | HTTP error | edge retries while the frames are still in the ring buffer; audited as missing |
| Regional central node fails (product) | `fp/node/{id}/status` offline | neighbour node adds the zone to its set, publishes retained `fp/z/{zone}/owner`, subscribes, rebuilds from retained incidents |

---

## 16. Load and latency

**Demo (one laptop)**
| Flow | Estimate |
|---|---|
| Frames sim → edge | 30 frames/s × ~150 KB ≈ 4.5 MB/s on localhost |
| Inference | 30 calls/s; nano/small model at 640 ≈ 3–5 ms each on the 4070 → ~15 % of one GPU |
| Tracks edge → central | dense pit camera ~500 tracks × ~90 B ≈ 45 KB/msg; ≤ 1.4 MB/s total |
| People dots | 5,000 × ~12 B × 2 Hz ≈ 120 KB/s |
| VRAM | HDRP scene 4–5 GB + 2–3 models ~1 GB: tight, checked in Phase 7 (fallback DD §4) |
| RAM | 7 edges × ≤ 1 GB + central + Unity ×3 ≈ 16–20 GB of 32 |

**Latency target:** frame → tracks at central < 150 ms; candidate → incident raised = persistence window + < 1 s; operator command → phone < 1 s; route recompute every 5 s.

**Product (rough):** 150 sensors × 10 fps × ~30 KB ≈ 45 MB/s of tracks site-wide. That is why topics are zone-scoped: 4–6 regional brokers bridge only their zones (~10 MB/s each), and the fixed cameras and drone ground stations are wired, not on Wi-Fi.

---

## 17. Trade-offs

| Decision | Chosen | Gave up | Why |
|---|---|---|---|
| Frame transport sim → edge | MQTT binary, `dev/` namespace | RTSP realism | one client library in Unity; `FrameSource` interface keeps RTSP as the product path |
| Zone partitioning | edge splits tracks by zone | per-sensor topics | regional nodes subscribe only to their zones; a sensor at a zone border appears in two zone streams |
| Cross-camera fusion | best sensor per ground cell, no re-ID | accuracy of fused tracks | anonymity by design, no double counting, simple; temporal models stay per sensor |
| Analyzer placement | configuration (edge or centre) | one fixed place | "edge sends candidates" and "centre runs temporal models" both hold; models move as budgets allow |
| Analyzer state | stateless over windows | streaming efficiency | trivial testing, replay and failover |
| Encoding | JSON | protobuf/MessagePack size and speed | debuggable with any MQTT client in 48 h; revisit at product scale |
| Stage audio | timecode + precomputed cue timeline | live audio analysis | reliable for the demo with known tracks; live analysis is the product path behind `CueDetector` |
| State and recovery | retained MQTT messages + JSONL audit | a database | no extra service; good enough for one site |
| Orchestrator | one per site | per-region orchestrators | drones cross zones; the fleet is small |
| Training labels | rich JSONL, converters by S | YOLO straight from Unity | S changes formats without Unity work |
| Rate control | the system asks cameras for fps | simulator guessing from ground truth | keeps ground truth out of the system's loop |

**Known risks**
- Visible-pixel boxes need an instance-mask pass in HDRP with VAT instancing; until then `bbox_source: bounds` is noisy in dense crowds.
- MQTT with ~4.5 MB/s of frames on Docker Desktop's WSL2 networking is untested; if it is slow, the broker port mapping or a second broker for `dev/` is the fix (Phase 7).
- One JSON tracks message per frame per zone may be large for the densest camera; we can drop `kp` or raise compression later.
- **Small people from drones.** Back-of-envelope: at 60 m with an 80° field of view and a 1280 px frame, a person is ~6–8 px wide, ~3–4 px after resizing to the 640 edge input; with 45° it is ~6 px at 640. Detection fails at that size. This hits critical density (where counting by detection already undercounts) and the demo's second source for the fallen person (the tethered drone). Options: a narrower drone field of view, 1280 input or 2×2 tiling for drone sensors only (which would amend DD §10.4: 640 input, no heavy tiling at the edge), and the crowd counter. Measured in the first realism test, not assumed.
- **Sim-to-real.** In the demo the models see simulator frames, the same domain they were trained on, so demo quality is mostly a question of data volume and variety. Transfer to real images is measured on VisDrone and DroneCrowd and reported as it is.

---

## 18. What we would revisit as it grows

1. Binary encoding (protobuf) and delta-compressed tracks once sensors exceed ~50.
2. Regional brokers with bridging, then an MQTT cluster (EMQX/HiveMQ) for HA.
3. A real database (Postgres) for incidents, audit and evidence metadata; object storage for clips.
4. Cross-camera fusion with ground-plane tracking (still without appearance re-ID).
5. Live audio cue detection for DJ sets; MC keyword spotting on the device.
6. Real auth: SSO for apps, per-device certificates, per-role ACLs generated from `teams.yaml`.
7. Orchestrator HA pair and per-region fleets; MAVLink bridge to real ground stations.
8. KubeEdge fleet rollout of models and edge images (DD §7).

---

## 19. Open points for the teammate (confirm before freezing v1)

**Closed in Phase 3 (12 Dec 2026):** every default below stands, with the changes to points 5 and 7 and the added point 8.

| # | Question | Proposed default |
|---|---|---|
| 1 | Detector classes | v1: two classes, `person` and `person_down`: one model, the fastest path. Known risks: sitting people look like fallen ones, real sets (VisDrone) have no `person_down`, and the class is rare. Labels keep `sitting` separate, so S can switch to one class plus a posture classifier on crops without new exports. |
| 2 | Keypoints | COCO-17, mapped from the avatar skeleton, with COCO visibility flags (0/1/2). Useful only from close cameras; models must work without them. |
| 3 | Analyzer windows and rate | Called at 2 Hz. Windows: fallen person 10 s, fight 4 s, moshpit 10 s (enough cycles to see circular motion). Trained and evaluated on 5 fps tracks with dropped frames. Central persistence for these is 1 s (section 6.4). |
| 4 | Clip episodes | 10–30 s at 10 fps, labels every frame, images every 5th frame; still episodes for detector data (1 frame per camera, many cameras). |
| 5 | Rule twins | S takes the baselines of his own models (fallen person, fight) and the audio cue rule. Andrei takes the intrusion polygon and the density thresholds (geometry on his ground map), written in `ml/festpulse_ml/rules/` through a PR that S reviews. The crowd counter is S's and required. **Added in Phase 3:** the moshpit model gets a rule twin too, `cyclic-motion@1` (S): circular or radial, symmetric, repeating motion = normal; a person-down or asymmetric-aggression signal inside the pit = incident. Smoke/fire stays deferred, with no ticket. |
| 6 | Extra labels for counting models | None beyond `head` points; instance masks stay optional, on only when the mask pass works. Real data to mix in for counting: DroneCrowd. |
| 7 | Small people from drones (section 17) | Decide after the first realism test: render drone frames at 50, 70 and 120 m with two fields of view, run pretrained `yolo11n` at 640 and 1280 with and without 2×2 tiling, and pick the cheapest setup with acceptable recall. If it is 1280 or tiling, DD §10.4 is amended for drone sensors. **Phase 3:** G0 on real VisDrone already points to 1280 (recall 6.8% at 640, 21.6% at 1280), so DD §10.4 now says 1280 for drone sensors, provisionally; the realism test now mainly checks that the simulator behaves like VisDrone. |
| 8 | Detector gate G2 baseline | The simulator-trained detector must beat the detector fine-tuned on VisDrone only (not pretrained `yolo11n`) on held-out simulator episodes, and be no worse on VisDrone val (`docs/plan.md`, gate G2). |
