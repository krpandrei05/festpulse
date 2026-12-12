# Control-screen demo (stopgap)

A web control screen on top of `ml/scripts/run_pipeline.py`, until the Control app (`apps/`, Andrei) and MQTT exist. It lives in `ml/demo/` until Andrei agrees to move it to `apps/control/`.

```bash
ml/.venv/bin/pip install -e "ml[demo]"                 # websockets
ml/.venv/bin/python ml/demo/server.py --demo --loop    # synthetic pit episode, real time
# open http://localhost:8765/ and click "Enable sound"
```

Other sources: `ml/demo/server.py contracts/dataset-sample --episode ep-0001` (Unity images through the detector), `--live <episode folder>` (follow a folder the simulator writes), `--speed 4` to replay faster.

Live test without Unity: `ml/demo/feed_live.py contracts/dataset-sample ep-0001 /tmp/live --repeat 5` writes the sample's frames into `/tmp/live` at their recorded pace (frame first, then its label line), while `ml/demo/server.py --live /tmp/live` follows it.

![control screen, synthetic scenario](control-screen.png)

![control screen on the Unity sample: camera panel with the detector's boxes](control-screen-images.png)

What it shows, pushed 5 times a second over `ws://…/ws`:
- header: festival clock (the episode starts at 23:30), a **SIMULATION** badge on the synthetic scenario;
- the map (site frame, north up, 5 m grid): stage, front barrier, exits and team bases from `demo/site_demo.yaml` (a provisional site laid out for the synthetic scenario, used by default only with `--demo`; `--site` to force it); people from the perception bridge, red when `person_down`; density cells ≥ 2/m² (3x3 smoothed); the moshpit as an outline only; incidents: **detected = pulsing amber outline, confirmed = solid red**;
- for each open incident the nearest free team that answers it (`demo/site.py`: roles per incident type, teams from `config/teams.yaml`, one team per incident, oldest incident first, mutual aid from another zone when the zone's team is busy), with its ETA on the card ("Medic M2 · 28 s") and a dashed line on the map. ETA: straight line at 1.4 m/s, slowed by the crowd crossed (speed / (1 + people/m²)), until central's A* (architecture §6.4 item 7);
- a camera panel: the newest frame of the first camera with images and the detector's boxes (red = `person_down`), served at `/frame/<sensor>`; "synthetic scenario" when the source is labels;
- the stage panel from `config/cues/<track>.json` (`demo/stage.py`, a stagectx stand-in): countdown to the next drop, phase, energy, BPM and "Moshpit risk: maximum (drop window)" from the readiness;
- the moshpit state straight from `cyclic-motion@1` (central does not forward activities yet);
- incidents from central's `IncidentFlow`, ordered by level; a banner and a beep for a new or reminded alert to control;
- **Confirm / Dismiss / Resolve** send `{"cmd", "incident_id"}`; the server turns them into central `Command`s with role control. The operator confirms; the runner never does.

`demo/scenario.py`: 90 s seen by the sample's fixed camera: ~300 people at irregular spots in front of the barrier, denser towards the stage (~0.9/m² at the back, ~4/m² at the barrier), each swaying at their own pace; a circle pit in a ring of ~4.5/m²; a fall in the crowd at 25 s (incident at ~31 s), a fight from 38 to 46 s (incident at ~41 s) and someone down inside the pit at 55 s (pit turns `incident` at ~58 s, fallen person at ~61 s). Both falls are across the camera's view, the box-shape rule's good case. Track ids come from the simulator (`OracleTracker`), so the analyzers are shown without tracker errors; images go through ByteTrack.

Analyzers: `lying-persistence@1`, `asym-motion@1`, `cyclic-motion@1` (in central's host, plus directly for the moshpit state) and `density-threshold@1` on a ground map the runner builds (`festpulse_ml/perception/ground_map.py`, a stand-in for central's fusion step, architecture §6.4 item 2).
