"""The static configuration central reads (docs/architecture.md section 5): only the fields it uses."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Zone:
    id: str
    adjacent: tuple[str, ...] = ()
    stage: str | None = None


@dataclass(frozen=True)
class Site:
    zones: dict[str, Zone]


@dataclass(frozen=True)
class Team:
    id: str
    role: str
    zones: tuple[str, ...]  # "*" = every zone
    name: str = ""

    def covers(self, zone: str) -> bool:
        return "*" in self.zones or zone in self.zones


@dataclass(frozen=True)
class Action:
    kind: str
    role: str
    text: str


@dataclass(frozen=True)
class LevelRule:
    alert_roles: tuple[str, ...] = ()
    actions: tuple[Action, ...] = ()


@dataclass(frozen=True)
class TypeRule:
    title: str
    level: str  # the level of a new incident, unless its candidates ask for more
    levels: dict[str, LevelRule]


def _read(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_site(path: str | Path) -> Site:
    zones = [Zone(z["id"], tuple(z.get("adjacent", ())), z.get("stage")) for z in _read(path)["zones"]]
    return Site({z.id: z for z in zones})


def load_teams(path: str | Path) -> dict[str, Team]:
    teams = [Team(t["id"], t["role"], tuple(t["zones"]), t.get("name", t["id"]))
             for t in _read(path)["teams"]]
    return {t.id: t for t in teams}


def load_procedures(path: str | Path) -> dict[str, TypeRule]:
    data = _read(path)
    actions = {kind: Action(kind, a["role"], a["text"]) for kind, a in data["actions"].items()}
    return {
        type_: TypeRule(rule["title"], rule["level"], {
            level: LevelRule(tuple(r.get("alert_roles", ())),
                             tuple(actions[k] for k in r.get("actions", ())))
            for level, r in rule["levels"].items()
        })
        for type_, rule in data["incident_types"].items()
    }
