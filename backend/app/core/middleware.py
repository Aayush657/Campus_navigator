"""HTTP middleware: request logging, security headers and a request body size limit."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.core.errors import error_body

log = logging.getLogger("app.requests")


def register_middleware(app: FastAPI, max_request_bytes: int) -> None:
    @app.middleware("http")
    async def request_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()

        # Reject large bodies before reading them. Requests without Content-Length (chunked) are
        # refused for methods that carry a body, so the limit cannot be bypassed.
        if request.method in ("POST", "PUT", "PATCH"):
            length = request.headers.get("content-length")
            if length is None and request.headers.get("transfer-encoding"):
                return JSONResponse(error_body("length_required", "Content-Length is required."), 411)
            if length is not None and (not length.isdigit() or int(length) > max_request_bytes):
                return JSONResponse(error_body("payload_too_large", "The request body is too large."), 413)

        response = await call_next(request)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        # Path and status only: query strings and bodies may contain search terms or passwords.
        log.info(
            "%s %s -> %d in %.1f ms [%s]",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - started) * 1000,
            request_id,
        )
        return response
