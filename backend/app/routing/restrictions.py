"""Transport-mode rules: the only place that decides whether, and at what cost, a mode may use an edge.

Port of src/lib/modes.ts. Route cost = edge length x preference factor; a factor of 1 means
"pure shortest distance", above 1 makes the router accept a slightly longer route to avoid that
edge, and None means the edge is forbidden. Reported distance is always the physical length.

Dynamic restrictions (approved closures) are applied here too, through CostModel, so that the
search algorithms stay generic and know nothing about campuses.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from app.routing.models import Edge, Tags


class ModeId(StrEnum):
    WALK = "walk"
    CYCLE = "cycle"
    SKATE = "skate"


@dataclass(frozen=True, slots=True)
class ModeConfig:
    id: ModeId
    label: str
    speed_kmh: float
    """Average speed, used only for the time estimate."""
    access_key: str | None
    """OSM access key for this mode ("foot", "bicycle"); None when OSM has none."""
    obeys_oneway: bool
    forbidden_highways: frozenset[str] = frozenset()
    forbidden_surfaces: frozenset[str] = frozenset()
    highway_factor: dict[str, float] = field(default_factory=dict)
    service_factor: dict[str, float] = field(default_factory=dict)
    unknown_surface_factor: float = 1.0
    """Extra factor when an edge has no surface tag."""
    uses_cycle_paths: bool = False
    """Treat every cycle path (highway=cycleway, or surveyed good for cycling) as good for this mode."""

    @property
    def min_cost_factor(self) -> float:
        """Lower bound of cost / length over every edge this mode may use.

        A* multiplies its straight-line heuristic by this so that it never overestimates (admissible).
        Survey "yes" edges cost exactly their length, hence the min with 1.
        """
        return (
            min([1.0, *self.highway_factor.values()])
            * min([1.0, *self.service_factor.values()])
            * min(1.0, self.unknown_surface_factor)
        )


UNPAVED = frozenset(
    {
        "unpaved", "gravel", "fine_gravel", "dirt", "earth", "ground",
        "grass", "sand", "mud", "compacted", "pebblestone",
    }
)  # fmt: skip

MODES: dict[ModeId, ModeConfig] = {
    ModeId.WALK: ModeConfig(
        id=ModeId.WALK, label="Walking", speed_kmh=5, access_key="foot", obeys_oneway=False
    ),
    ModeId.CYCLE: ModeConfig(
        id=ModeId.CYCLE,
        label="Cycling",
        speed_kmh=15,
        access_key="bicycle",
        obeys_oneway=True,
        forbidden_highways=frozenset({"steps"}),
        # Assumption: footways are allowed unless tagged bicycle=no, but roads and cycle paths are preferred.
        highway_factor={"footway": 1.3, "pedestrian": 1.3, "path": 1.2, "cycleway": 0.9},
    ),
    ModeId.SKATE: ModeConfig(
        id=ModeId.SKATE,
        label="Skateboarding",
        speed_kmh=10,
        # Assumption: OSM has no skateboard access key, so skaters follow pedestrian access.
        access_key="foot",
        obeys_oneway=False,
        forbidden_highways=frozenset({"steps", "track"}),
        forbidden_surfaces=UNPAVED,
        # Assumption: highway=path is often rough; parking aisles and driveways have cars pulling out.
        highway_factor={"footway": 1, "path": 1.6, "service": 1.1},
        service_factor={"parking_aisle": 1.2, "driveway": 1.2},
        unknown_surface_factor=1.15,
        # From the campus survey: every cycle path is fine for skateboards too.
        uses_cycle_paths=True,
    ),
}

_NO = ("no", "private")


def _blocked(tags: Tags | None, mode: ModeConfig) -> bool:
    if not tags:
        return False
    # A specific tag (foot=yes) overrides a general one (access=private), as in OSM.
    specific = tags.get(mode.access_key) if mode.access_key else None
    return specific in _NO if specific else tags.get("access") in _NO


def edge_cost(e: Edge, mode: ModeConfig) -> float | None:
    """Cost of using edge e in this mode, or None when the mode may not use it."""
    t = e.tags
    if mode.obeys_oneway and e.against_oneway:
        return None
    if _blocked(e.barrier, mode):
        return None
    # Survey verdicts beat OSM tags and the guesses below: "yes" costs the plain length.
    is_cycle_path = t.get("highway") == "cycleway" or t.get("survey:cycle") == "yes"
    survey = t.get(f"survey:{mode.id.value}") or ("yes" if mode.uses_cycle_paths and is_cycle_path else None)
    if survey == "no":
        return None
    if survey == "yes":
        return e.length

    highway = t.get("highway", "")
    if highway in mode.forbidden_highways:
        return None
    surface = t.get("surface")
    if surface and surface in mode.forbidden_surfaces:
        return None
    if _blocked(t, mode):
        return None

    factor = mode.highway_factor.get(highway, 1.0)
    factor *= mode.service_factor.get(t.get("service", ""), 1.0)
    if not surface:
        factor *= mode.unknown_surface_factor
    return e.length * factor


def travel_seconds(metres: float, mode: ModeConfig) -> float:
    return metres / (mode.speed_kmh / 3.6)


CostFn = Callable[[Edge], float | None]


@dataclass(frozen=True, slots=True)
class CostModel:
    """Mode rules plus the closures in force for one request. Immutable, so safe to share."""

    mode: ModeConfig
    closed_segments: frozenset[str] = frozenset()

    def cost(self, e: Edge) -> float | None:
        if self.closed_segments and e.segment in self.closed_segments:
            return None
        return edge_cost(e, self.mode)
