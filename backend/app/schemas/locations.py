from __future__ import annotations

from pydantic import BaseModel

from app.routing.models import Place
from app.schemas.common import LatLngOut


class LocationOut(BaseModel):
    id: str
    name: str
    category: str
    lat: float
    lon: float
    source: str
    """"way/123" or "node/123" (OpenStreetMap), "survey", or "manual"."""
    entrances: list[LatLngOut]

    @classmethod
    def of(cls, p: Place) -> LocationOut:
        return cls(
            id=p.id,
            name=p.name,
            category=p.category,
            lat=p.lat,
            lon=p.lon,
            source=p.source,
            entrances=list(p.entrances),
        )


class LocationRef(BaseModel):
    id: str
    name: str
