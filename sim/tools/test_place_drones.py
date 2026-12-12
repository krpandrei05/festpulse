"""The committed drone layout (config/sensors.yaml, `flight` of config/site.yaml) covers the main
stage. Footprints are recomputed here by casting the image corners to the ground, independently
of the geometry in place_drones.py.

    .venv\\Scripts\\python -m pytest sim/tools
"""

import math
from pathlib import Path

import pytest
import yaml

from fp_contracts.site import load_sensors, load_site

import place_drones

REPO = Path(__file__).resolve().parents[2]
SITE = load_site(REPO / "config" / "site.yaml")
SENSORS = load_sensors(REPO / "config" / "sensors.yaml", SITE)
FLIGHT = yaml.safe_load((REPO / "config" / "site.yaml").read_text(encoding="utf-8"))["flight"]
ZONES = ["main-golden", "main-front"]
MAX_TETHER_M = 110.0  # DJI M300 on a ground power tether
MIN_CLEARANCE_M = 15.0


def footprint(position, heading_deg, pitch_deg, image, vfov_deg):
    """Ground polygon seen by a level camera at `position` (site frame, z up)."""
    h, p = math.radians(heading_deg), math.radians(pitch_deg)
    forward = (math.sin(h) * math.cos(p), math.cos(h) * math.cos(p), math.sin(p))
    right = (math.cos(h), -math.sin(h), 0.0)
    up = (-math.sin(h) * math.sin(p), -math.cos(h) * math.sin(p), math.cos(p))
    tv = math.tan(math.radians(vfov_deg) / 2)
    th = tv * image[0] / image[1]
    corners = []
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        ray = [f + sx * th * r + sy * tv * u for f, r, u in zip(forward, right, up)]
        assert ray[2] < 0, "the camera sees the horizon"
        t = -position[2] / ray[2]
        corners.append((position[0] + t * ray[0], position[1] + t * ray[1]))
    return corners


def inside(polygon, x, y):
    result = False
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            result = not result
    return result


def unseen(zone, footprints):
    return [c for c in place_drones.usable_cells(SITE, zone) if not any(inside(f, *c) for f in footprints)]


def counting(zone):
    drones = {t["drone"] for t in FLIGHT["tether_points"] if t["zone"] == zone}
    return [s for s in SENSORS if s.drone in drones]


@pytest.mark.parametrize("zone,area", [("main-golden", 3600), ("main-front", 15200)])
def test_the_usable_cells_leave_out_the_security_pit_and_the_structures(zone, area):
    cells = place_drones.usable_cells(SITE, zone)
    assert len(cells) * SITE.ground_cell_m ** 2 == pytest.approx(area, rel=0.05)
    assert all(SITE.zone_at(*c) == zone for c in cells)


@pytest.mark.parametrize("zone,drones", [("main-golden", 1), ("main-front", 6)])
def test_the_counting_drones_of_a_zone_see_all_of_it(zone, drones):
    cameras = counting(zone)
    assert len(cameras) == drones
    views = [footprint(c.mount.position, c.mount.heading_deg, c.mount.pitch_deg, c.image, c.vfov_deg)
             for c in cameras]
    assert unseen(zone, views) == []


def test_every_counting_camera_looks_straight_down_from_80_m():
    for zone in ZONES:
        for c in counting(zone):
            assert (c.kind, c.mount.position[2], c.mount.pitch_deg, c.image) == ("tethered", 80, -90, (2560, 1440))


def test_every_tether_reaches_its_tower():
    towers = [place_drones.centroid(o.polygon) for o in SITE.walkable.obstacles if o.kind == "tower"]
    mounts = {s.drone: s.mount.position for s in SENSORS if s.mount and s.drone}
    for tether in FLIGHT["tether_points"]:
        x, y, z = mounts[tether["drone"]]
        ax, ay = tether["position"]
        assert min(math.dist((ax, ay), t) for t in towers) < 0.1
        assert math.hypot(x - ax, y - ay, z) <= MAX_TETHER_M


@pytest.mark.parametrize("zone", ZONES)
def test_the_two_patrol_drones_of_a_zone_see_all_of_it_between_their_stops(zone):
    routes = [r for r in FLIGHT["patrol_routes"] if r["zone"] == zone]
    assert len(routes) == 2
    by_drone = {s.drone: s for s in SENSORS if s.kind == "free"}
    views = []
    for route in routes:
        camera = by_drone[route["drone"]]
        assert camera.mount is None and camera.fps == 5 and route["dwell_s"] == 15
        for stop in route["stops"]:
            assert stop["position"][2] == 80 and stop["pitch_deg"] == -60
            views.append(footprint(stop["position"], stop["heading_deg"], stop["pitch_deg"],
                                   camera.image, camera.vfov_deg))
    assert unseen(zone, views) == []


def test_patrol_drones_keep_clear_of_the_counting_drones_at_the_same_height():
    hovering = [s.mount.position[:2] for zone in ZONES for s in counting(zone)]
    for route in FLIGHT["patrol_routes"]:
        stops = [s["position"][:2] for s in route["stops"]]
        for a, b in zip(stops, stops[1:] + stops[:1]):
            for i in range(101):
                point = [a[k] + (b[k] - a[k]) * i / 100 for k in (0, 1)]
                assert min(math.dist(point, h) for h in hovering) >= MIN_CLEARANCE_M, route["drone"]


@pytest.mark.parametrize("name", ["sensors.yaml", "site.yaml"])
def test_the_config_files_hold_what_the_script_generates(name):
    text = (REPO / "config" / name).read_text(encoding="utf-8")
    assert place_drones.rendered(SITE)[name] in text
