"""The demo's provisional site: stage, barrier, exits, team bases, and who answers what.

ETA is a straight line from the team's base to the incident, walked at walk_mps and
slowed by the crowd it crosses (speed / (1 + crowd_slowdown x density), the density of
the ground map cells on the way). Central's A* over walkable cells (architecture §6.4
item 7) replaces this once it exists.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml


@dataclass(frozen=True)
class Responder:
    team_id: str
    name: str
    role: str
    eta_s: float
    path: list[tuple[float, float]]


class DemoSite:
    def __init__(self, path: str | Path, teams_yaml: str | Path):
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if "site" in data:                       # geometry from config/site.yaml, by id
            data = {**data, **_from_site(Path(path).parent / data["site"], data)}
        teams = {t["id"]: t for t in yaml.safe_load(Path(teams_yaml).read_text(encoding="utf-8"))["teams"]}
        self.zone = data["zone"]
        self.stage = [tuple(p) for p in data["stage"]]
        self.barrier = [tuple(p) for p in data["barrier"]]
        self.exits = data["exits"]
        self.zones = data.get("zones", [])          # outlines, from config/site.yaml only
        # the live site files (sim/demo/site_festival.yaml) list none: use the site plan's
        self.landmarks = data.get("landmarks") or _plan_landmarks()
        self.teams = [{"id": tid, "name": t.get("label", teams[tid].get("name", tid)),
                       "role": teams[tid]["role"], "zones": teams[tid]["zones"],
                       "x": float(t["at"][0]), "y": float(t["at"][1])}
                      for tid, t in data["teams"].items() if tid in teams]
        self.responders = data["responders"]
        self.walk_mps, self.slowdown = float(data["walk_mps"]), float(data["crowd_slowdown"])
        h, m, s = (int(v) for v in str(data.get("clock_start", "00:00:00")).split(":"))
        self.clock_start_s = h * 3600 + m * 60 + s

    def clock(self, t: float | None) -> str | None:
        if t is None:
            return None
        s = int(self.clock_start_s + t) % 86400
        return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"

    def static(self) -> dict:
        return {"stage": self.stage, "barrier": self.barrier, "exits": self.exits, "zones": self.zones,
                "teams": [{k: t[k] for k in ("id", "name", "role", "x", "y")} for t in self.teams]}

    def place(self, x: float, y: float, zone: str) -> str:
        """The incident's place in words: \"main-front · 12 m in front of Main stage sound tower\",
        from the nearest landmark within 60 m and its facing (architecture §6.4 item 7)."""
        best = min(self.landmarks, key=lambda m: math.dist(m["point"], (x, y)), default=None)
        if best is None or math.dist(best["point"], (x, y)) > 60:
            return zone
        dx, dy = x - best["point"][0], y - best["point"][1]
        bearing = math.degrees(math.atan2(dx, dy)) % 360       # clockwise from north
        rel = (bearing - best["facing"] + 360) % 360
        side = ("in front of" if rel < 45 or rel >= 315 else "right of" if rel < 135
                else "behind" if rel < 225 else "left of")
        return f"{zone} · {round(math.dist(best['point'], (x, y)))} m {side} {best['name']}"

    def eta_s(self, a: tuple[float, float], b: tuple[float, float], grid=None, step_m: float = 0.5) -> float:
        n = max(1, int(math.dist(a, b) / step_m))
        total = 0.0
        for i in range(n):
            x = a[0] + (b[0] - a[0]) * (i + 0.5) / n
            y = a[1] + (b[1] - a[1]) * (i + 0.5) / n
            d = _density_at(grid, x, y)
            total += (math.dist(a, b) / n) / (self.walk_mps / (1 + self.slowdown * d))
        return total

    def nearest(self, incident_type: str, at: tuple[float, float], zone: str, grid=None,
                busy: set[str] = frozenset()) -> Responder | None:
        """The fastest free team, by role in order: first those that serve the zone, then
        any other team of the role (mutual aid); if all are busy, the fastest of the zone's."""
        for role in self.responders.get(incident_type, []):
            of_role = [t for t in self.teams if t["role"] == role]
            local = [t for t in of_role if "*" in t["zones"] or zone in t["zones"]]
            for options in ([t for t in local if t["id"] not in busy],
                            [t for t in of_role if t["id"] not in busy], local):
                if options:
                    best = min(options, key=lambda t: self.eta_s((t["x"], t["y"]), at, grid))
                    return Responder(best["id"], best["name"], role,
                                     round(self.eta_s((best["x"], best["y"]), at, grid)),
                                     [(best["x"], best["y"]), (float(at[0]), float(at[1]))])
        return None

    def assign(self, incidents: list[dict], zone: str, grid=None) -> dict[str, Responder | None]:
        """One team per open incident, the oldest incident served first."""
        busy: set[str] = set()
        out = {}
        for inc in sorted(incidents, key=lambda i: i["t_first"] or 0.0):
            r = self.nearest(inc["type"], (inc["x"], inc["y"]), zone, grid, busy)
            if r is not None:
                busy.add(r.team_id)
            out[inc["id"]] = r
        return out


SITE_PLAN = Path(__file__).resolve().parents[2] / "config" / "site.yaml"


def _plan_landmarks(site_yaml: Path = SITE_PLAN) -> list[dict]:
    """The landmarks of config/site.yaml (sound tower, gates), for place() in words."""
    if not site_yaml.exists():
        return []
    return yaml.safe_load(site_yaml.read_text(encoding="utf-8")).get("landmarks", [])


def _from_site(site_yaml: Path, data: dict) -> dict:
    """Stage, barrier and exits of the screen taken from the site file: the stage is a
    `walkable.obstacles` polygon, the barrier a `fences` line, the exits `landmarks` points."""
    site = yaml.safe_load(site_yaml.read_text(encoding="utf-8"))
    obstacles = {o["id"]: o for o in site.get("walkable", {}).get("obstacles", [])}
    fences = {f["id"]: f for f in site.get("fences", [])}
    marks = {m["id"]: m for m in site.get("landmarks", [])}
    return {"stage": obstacles[data["stage_obstacle"]]["polygon"],
            "barrier": fences[data["barrier_fence"]]["points"],
            "exits": [{"id": i, "name": marks[i]["name"], "at": marks[i]["point"]}
                      for i in data["exit_landmarks"]],
            "zones": [{"id": z["id"], "name": z.get("name", z["id"]), "polygon": z["polygon"]}
                      for z in site.get("zones", []) if z["id"] in data.get("show_zones", [])],
            "landmarks": site.get("landmarks", [])}


def _density_at(grid, x: float, y: float) -> float:
    if grid is None:
        return 0.0
    c = int((x - grid.origin[0]) // grid.cell_m)
    r = int((y - grid.origin[1]) // grid.cell_m)
    if 0 <= r < grid.density.shape[0] and 0 <= c < grid.density.shape[1]:
        d = float(grid.density[r, c])
        return d if np.isfinite(d) else 0.0
    return 0.0
