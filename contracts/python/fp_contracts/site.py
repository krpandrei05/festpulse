"""Static site configuration (config/site.yaml): docs/architecture.md sections 4 and 5.

Positions are in the site frame: x east, y north, metres from `geo_origin`.
The C# twin is sim/Assets/FestPulse/Data/SiteConfig.cs; both are tested against
contracts/examples/site/.
"""

import math
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

Point = tuple[float, float]
Polygon = list[Point]


class SiteError(ValueError):
    """A site file that cannot be used; the message says why."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class GeoPoint(_Frozen):
    lat: float
    lon: float


class Zone(_Frozen):
    id: str
    name: str
    polygon: Polygon
    adjacent: list[str] = []
    stage: str | None = None
    owner_node: str


class Stage(_Frozen):
    id: str
    name: str
    position: Point
    front_zones: list[str]


class RestrictedArea(_Frozen):
    id: str
    zone: str
    polygon: Polygon


class Obstacle(_Frozen):
    id: str
    kind: str
    polygon: Polygon


class Walkable(_Frozen):
    obstacles: list[Obstacle] = []


class Landmark(_Frozen):
    id: str
    name: str
    point: Point
    facing: float  # heading in degrees, clockwise from north


class Mount(_Frozen):
    position: tuple[float, float, float]  # site frame, z up
    heading_deg: float  # clockwise from north
    pitch_deg: float  # negative looks down


class Sensor(_Frozen):
    id: str
    kind: Literal["fixed", "tethered", "free"]
    modality: Literal["rgb", "thermal"]
    drone: str | None = None
    model: str
    fps: float
    image: tuple[int, int]  # width, height in pixels
    vfov_deg: float
    mount: Mount | None = None  # fixed cameras only; drone cameras get poses from telemetry


class _SensorFile(_Frozen):
    sensors: list[Sensor]


class Fence(_Frozen):
    id: str
    kind: str  # perimeter | barrier
    points: list[Point]  # polyline; a closed fence repeats its first point


class Site(_Frozen):
    geo_origin: GeoPoint
    bounds: tuple[float, float, float, float]  # x_min, y_min, x_max, y_max
    ground_cell_m: float
    zones: list[Zone]
    stages: list[Stage] = []
    restricted_areas: list[RestrictedArea] = []
    fences: list[Fence] = []
    walkable: Walkable = Walkable()
    landmarks: list[Landmark] = []

    def zone_at(self, x: float, y: float) -> str | None:
        """Id of the first listed zone containing the point, so a catch-all zone goes last."""
        for zone in self.zones:
            if _contains(zone.polygon, x, y):
                return zone.id
        return None

    def to_site(self, lat: float, lon: float) -> Point:
        per_lat, per_lon = _metres_per_degree(self.geo_origin.lat)
        return ((lon - self.geo_origin.lon) * per_lon, (lat - self.geo_origin.lat) * per_lat)

    def to_geo(self, x: float, y: float) -> tuple[float, float]:
        """(lat, lon) of a ground position."""
        per_lat, per_lon = _metres_per_degree(self.geo_origin.lat)
        return (self.geo_origin.lat + y / per_lat, self.geo_origin.lon + x / per_lon)

    def restricted_polygons(self) -> list[Polygon]:
        """The `areas` argument of intrusion-polygon@1."""
        return [list(area.polygon) for area in self.restricted_areas]


def load_site(path: str | Path) -> Site:
    try:
        site = Site.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    except (ValidationError, yaml.YAMLError) as e:
        raise SiteError(f"{path}: {e}") from e
    problem = next(_problems(site), None)
    if problem:
        raise SiteError(f"{path}: {problem}")
    return site


def load_sensors(path: str | Path, site: Site | None = None) -> list[Sensor]:
    """config/sensors.yaml. With `site`, mounts must lie inside its bounds."""
    try:
        sensors = _SensorFile.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8"))).sensors
    except (ValidationError, yaml.YAMLError) as e:
        raise SiteError(f"{path}: {e}") from e
    problem = next(_sensor_problems(sensors, site), None)
    if problem:
        raise SiteError(f"{path}: {problem}")
    return sensors


def _sensor_problems(sensors: list[Sensor], site: Site | None):
    ids = [s.id for s in sensors]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        yield f"duplicate sensor id {dup}"
    for s in sensors:
        if s.kind == "fixed" and s.mount is None:
            yield f"{s.id}: a fixed camera needs a mount"
        if s.kind != "fixed" and s.drone is None:
            yield f"{s.id}: a {s.kind} camera needs a drone"
        if site and s.mount:
            x0, y0, x1, y1 = site.bounds
            x, y, _ = s.mount.position
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                yield f"{s.id}: mount outside bounds"


def _problems(site: Site):
    for what, items in (("zone", site.zones), ("stage", site.stages),
                        ("restricted area", site.restricted_areas),
                        ("obstacle", site.walkable.obstacles), ("landmark", site.landmarks)):
        ids = [i.id for i in items]
        for dup in sorted({i for i in ids if ids.count(i) > 1}):
            yield f"duplicate {what} id {dup}"

    x0, y0, x1, y1 = site.bounds
    for item in (*site.zones, *site.restricted_areas, *site.walkable.obstacles):
        if len(item.polygon) < 3:
            yield f"{item.id}: a polygon needs at least 3 points"
        elif _crosses_itself(item.polygon):
            yield f"{item.id}: the polygon crosses itself"
        if not all(x0 <= x <= x1 and y0 <= y <= y1 for x, y in item.polygon):
            yield f"{item.id}: polygon point outside bounds"

    for fence in site.fences:
        if len(fence.points) < 2:
            yield f"{fence.id}: a fence line needs at least 2 points"
        if not all(x0 <= x <= x1 and y0 <= y <= y1 for x, y in fence.points):
            yield f"{fence.id}: fence point outside bounds"

    zones = {z.id: z for z in site.zones}
    stages = {s.id for s in site.stages}
    for zone in site.zones:
        for other in zone.adjacent:
            if other not in zones:
                yield f"{zone.id}: unknown zone {other} in adjacent"
            elif zone.id not in zones[other].adjacent:
                yield f"adjacency is not symmetric: {zone.id} -> {other}"
        if zone.stage is not None and zone.stage not in stages:
            yield f"{zone.id}: unknown stage {zone.stage}"
    for area in site.restricted_areas:
        if area.zone not in zones:
            yield f"{area.id}: unknown zone {area.zone}"
    for stage in site.stages:
        for front in stage.front_zones:
            if front not in zones:
                yield f"{stage.id}: unknown zone {front} in front_zones"
            elif zones[front].stage != stage.id:
                yield f"{front} is a front zone of {stage.id} but does not name it"


def _crosses_itself(polygon: Polygon) -> bool:
    def side(a: Point, b: Point, c: Point) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    edges = list(zip(polygon, polygon[1:] + polygon[:1]))
    for i, (a, b) in enumerate(edges):
        for c, d in edges[i + 2:]:
            if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
                return True
    return False


def _metres_per_degree(lat: float) -> tuple[float, float]:
    """WGS84 metres per degree of latitude and of longitude at `lat`: a flat local frame,
    good to centimetres over a festival site."""
    phi = math.radians(lat)
    return (111132.92 - 559.82 * math.cos(2 * phi) + 1.175 * math.cos(4 * phi),
            111412.84 * math.cos(phi) - 93.5 * math.cos(3 * phi))


def _contains(polygon: Polygon, x: float, y: float) -> bool:
    inside = False
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            inside = not inside
    return inside
