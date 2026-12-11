# FestPulse

FestPulse orchestrates fixed cameras and drones for festival crowd safety. It detects safety incidents anonymously and coordinates response teams until each incident is resolved.

## Language

### From sensor to response

**Detection**:
One person or object found in one frame by one sensor.
_Avoid_: Hit, observation

**Track**:
One person followed over time by one sensor, with an ID local to that sensor. Tracks are never linked across sensors.
_Avoid_: Identity, person ID

**Candidate**:
One sensor's suspicion that an incident of a given type is happening, with a confidence. It is computed by an analyzer at the sensor's edge node or, for temporal models, at the central node from that sensor's tracks. Never shown to any role.
_Avoid_: Candidate event, event, suspicion

**Incident**:
A safety situation the central system has raised, from two sources or from persistence over time. It starts in the `detected` state; the operator then confirms or dismisses it. It moves through the incident flow until it is resolved or handed over.
_Avoid_: Event, case

**Incident type**:
The kind of incident: restricted-zone intrusion, critical density, fallen person, fight, or smoke/fire.
_Avoid_: Event type, event

**Alert**:
The notification of an incident to a role, with a level of critical, attention or info.
_Avoid_: Alarm, notification, event

### Site and teams

**Zone**:
A part of the festival site (a stage's front, the food court, a gate, the beach) with its own responsible teams. An incident belongs to the zone where it happens, and its alerts reach that zone's teams first.
_Avoid_: Area, sector, region

**Edge node**:
The compute next to one sensor (a fixed camera, or a drone's ground station) that turns its video into detections and candidates.
_Avoid_: Edge device, box

**Sensor**:
One camera: fixed, on a tethered drone, or on a free-flying drone. A drone with an RGB and a thermal camera carries two sensors.
_Avoid_: Device, feed

**Analyzer**:
A swappable module that turns tracks (one sensor's) or the ground map (one zone's) into candidates. Every model analyzer has a rule twin with the same interface.
_Avoid_: Detector (a detector works on single frames)

**Central node**:
The compute that fuses edge nodes' data for its zones, raises incidents and proposes drone missions. The product may have several, one per group of zones.
_Avoid_: Server, backend, hub

**Mission**:
A task the orchestrator gives one drone: patrol, standby, verify, beacon or replace. Verify and beacon missions leave the approved route and need the pilot's approval.
_Avoid_: Task, job

### Simulator

**Scenario**:
A scripted, repeatable situation in the simulator's world (a person falls in the pit, a fight starts), started by a key like a QA test. The system never sees the scenario, only its effects through the sensors.
_Avoid_: Script, test case, event

### Stage awareness

**Stage cue**:
A moment in a stage's show that changes crowd behaviour: a build-up, a drop, or an artist's call to the crowd.
_Avoid_: Event, music event

**Readiness level**:
How prepared teams and drones near a stage must be, from its stage cues: normal, elevated or maximum. It never suppresses an alert.
_Avoid_: Attention level (attention is an alert level)
