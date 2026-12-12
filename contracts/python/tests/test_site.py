"""config/site.yaml loader: docs/architecture.md sections 4 and 5."""

from pathlib import Path

import pytest
import yaml

from fp_contracts.site import SiteError, load_sensors, load_site

FIXTURES = Path(__file__).resolve().parents[2] / "examples" / "site"
QUERIES = yaml.safe_load((FIXTURES / "queries.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def site():
    return load_site(FIXTURES / "minimal.yaml")


@pytest.mark.parametrize("case", QUERIES["zone_at"], ids=lambda c: str(c["zone"]))
def test_a_ground_point_belongs_to_the_first_zone_that_contains_it(site, case):
    assert site.zone_at(*case["point"]) == case["zone"]


def test_restricted_polygons_are_ready_for_the_intrusion_rule(site):
    assert site.restricted_polygons() == [[(20, 0), (30, 0), (30, 8), (20, 8)]]


@pytest.mark.parametrize("case", QUERIES["geo"], ids=lambda c: f"{c['lat']},{c['lon']}")
def test_gps_points_convert_to_metres_from_the_origin_and_back(site, case):
    assert site.to_site(case["lat"], case["lon"]) == pytest.approx(case["xy"], abs=0.01)
    assert site.to_geo(*case["xy"]) == pytest.approx((case["lat"], case["lon"]), abs=2e-7)


def test_fences_are_open_lines(site):
    assert [(f.id, f.kind, f.points) for f in site.fences] == [("pit-barrier", "barrier", [(10, 9), (40, 9)])]


INVALID = sorted((FIXTURES / "invalid").glob("*.yaml"))


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.stem)
def test_a_broken_site_is_refused_and_the_message_says_why(path):
    expected = path.read_text(encoding="utf-8").splitlines()[0].removeprefix("# expect: ")
    with pytest.raises(SiteError, match=expected):
        load_site(path)


def test_a_fixed_camera_has_a_mount_and_a_drone_camera_names_its_drone(site):
    fixed, tethered = load_sensors(FIXTURES / "sensors.yaml", site)
    assert (fixed.id, fixed.mount.position, fixed.mount.heading_deg, fixed.mount.pitch_deg) == (
        "cam-foh-1", (25, 45, 12), 180, -18)
    assert (tethered.id, tethered.drone, tethered.mount) == ("drone-t1-rgb", "drone-t1", None)


@pytest.mark.parametrize("path", sorted((FIXTURES / "invalid_sensors").glob("*.yaml")), ids=lambda p: p.stem)
def test_a_broken_sensor_list_is_refused_and_the_message_says_why(site, path):
    expected = path.read_text(encoding="utf-8").splitlines()[0].removeprefix("# expect: ")
    with pytest.raises(SiteError, match=expected):
        load_sensors(path, site)


REPO = Path(__file__).resolve().parents[3]


def test_the_festival_files_load():
    festival = load_site(REPO / "config" / "site.yaml")
    cameras = load_sensors(REPO / "config" / "sensors.yaml", festival)
    assert {"cam-foh-1", "cam-pole-2", "cam-pole-3", "cam-gate-main", "cam-backstage-1",
            "drone-t1-rgb", "drone-t2-rgb",
            *(f"drone-c{n}-rgb" for n in range(1, 8)),
            *(f"drone-p{n}-rgb" for n in range(1, 5))} == {c.id for c in cameras}
    assert festival.zone_at(215, 265) == "main-golden"
    assert festival.restricted_polygons()
