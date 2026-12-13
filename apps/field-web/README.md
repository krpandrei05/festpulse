# FestPulse Field (web, demo)

The phone of a response team, as a phone-shaped browser window (DD §7, §11). It stands in for the
Unity Field app of plan Phase 6 (#21), which was not built: same role picker, alert, pin, landmark
and incident steps, without MQTT or an APK.

## Run

The control demo server serves it at `/field`, next to the control screen at `/`:

```powershell
ml\.venv\Scripts\python ml/demo/server.py --live sim\Recordings\live\episodes\ep-live --site sim/demo/site_festival.yaml
```

Open `http://localhost:8765/` (control) and `http://localhost:8765/field` (phone) in two windows.
On the phone pick **Medic** and the team (`Ambulance (main gate)` on the festival site); the tap
also turns the sound on (browser rule). After a reload, tap **Start shift**.

## What it does

- Only incidents dispatched to the signed-in team show up, so nothing reaches the phone before the
  operator confirms (DD §3.3). **Confirm** on the control screen also dispatches the team the card
  proposes ("Ambulance (main gate) · 35 s").
- A new alert shakes the window and plays a sound (vibration on a laptop, DD §11); an alert not yet
  accepted repeats every 10 s.
- The alert: type and level, the place in words from the nearest landmark of `config/site.yaml`
  ("13 m right of Sound tower"), a north-up map with the pin, its uncertainty circle (`sigma`) and
  the team's route, the ETA.
- Map | Drone: once the drone that saw the incident has sent a frame, a second tab shows its image,
  close on the person down (red box only); a tap shows the whole frame. When frames stop (a
  patrolling drone sends none), the last frame stays, dimmed, with its age.
- Steps confirmed → sent → accepted → on the way → on scene → resolved, each with its own timer.
  One large button always shows the next step; the team's taps go to central's `IncidentFlow` as
  the team (`actor: {role, team_id}`), so they land in the incident timeline and the audit log.

## Known debt

- The page talks to the demo websocket in `ml/demo/server.py` (S's stopgap), not to MQTT
  (architecture §6.7). After the demo the server moves to `services/` and the apps to MQTT.
- "On scene" is a tap: there is no team position, so central cannot set it at 10 m by itself.
- The Drone tab centres on the first person-down box in the frame, not on the incident's own person:
  the page has no image-to-ground mapping.
- Security, steward and fire use the same screen; only the medic flow was rehearsed.
