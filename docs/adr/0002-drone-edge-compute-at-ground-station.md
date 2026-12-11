# Drone edge compute sits at the ground station

For both free-flying and tethered drones, the edge compute box (Jetson Orin class) sits at the drone's ground station, not on board. Video reaches it over the drone's own point-to-point video link, and only data (detections, ground positions, candidates) goes onto the festival network, so principle 4 ("send data, not video") still holds while the drone does not carry the box's weight and power draw, which would shorten 20–40 minute flights further.

## Consequences

- Detection quality depends on the video link's quality and latency; a lost link means a blind drone, the same as a lost camera.
- Fixed cameras keep their compute box next to the camera.
