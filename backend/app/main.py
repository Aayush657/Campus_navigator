"""FastAPI application factory.

create_app() wires settings, the database, the routing graph and the HTTP layer together.
Tests call it with their own settings; uvicorn runs `app.main:create_app --factory`.
"""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.middleware import register_middleware
from app.core.rate_limit import RateLimiter
from app.db.session import make_engine, make_session_factory
from app.routing.graph import load_network
from app.services.routing import RoutingService

log = logging.getLogger("app")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # The graph is built once at startup and shared read-only, never rebuilt per request.
        started = time.perf_counter()
        network = load_network(settings.campus_data_dir)
        log.info(
            "campus graph loaded: %d nodes, %d edges, %d locations in %.0f ms",
            len(network.adj),
            network.edge_count,
            len(network.places),
            (time.perf_counter() - started) * 1000,
        )
        engine = make_engine(settings.database_url)
        app.state.network = network
        app.state.routing = RoutingService(network, settings)
        app.state.session_factory = make_session_factory(engine)
        yield
        engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="Campus routing, accounts, saved trips and community obstacle reports for TIET Patiala.",
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    app.state.rate_limiter = RateLimiter()
    register_error_handlers(app)
    register_middleware(app, settings.max_request_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(api_router)
    return app
