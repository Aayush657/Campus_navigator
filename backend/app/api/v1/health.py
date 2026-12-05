from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DB, NetworkDep, SettingsDep

router = APIRouter(tags=["health"])


@router.get("/health", summary="API and database status")
def health(db: DB, settings: SettingsDep, net: NetworkDep) -> JSONResponse:
    """200 when everything works, 503 when the database is unreachable (used by Docker health checks)."""
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except SQLAlchemyError:
        database = "unavailable"
    ok = database == "ok"
    body = {
        "status": "ok" if ok else "degraded",
        "database": database,
        "version": settings.version,
        "graph": {"nodes": len(net.adj), "edges": net.edge_count, "locations": len(net.places)},
    }
    return JSONResponse(body, status_code=200 if ok else 503)
