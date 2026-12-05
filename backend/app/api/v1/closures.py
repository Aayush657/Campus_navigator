from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import DB, NetworkDep
from app.schemas.reports import ActiveClosureOut
from app.services import closures as service

router = APIRouter(prefix="/closures", tags=["closures"])


@router.get("", summary="Paths closed right now, with geometry for the map")
def active_closures(db: DB, net: NetworkDep) -> list[ActiveClosureOut]:
    return service.list_active(db, net)
