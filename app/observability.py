"""Prometheus metrics and one JSON log line per request."""

import json
import logging
import time
import uuid

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

LINKS = Counter("links_created_total", "Short links created")
REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
DURATION = Histogram("http_request_duration_seconds", "Request duration", ["route"])
log = logging.getLogger("shortlink")


def setup(app: FastAPI) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.middleware("http")
    async def observe(request: Request, call_next):
        start, status = time.perf_counter(), 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            seconds = time.perf_counter() - start
            route = getattr(request.scope.get("route"), "path", "unmatched")
            REQUESTS.labels(request.method, route, str(status)).inc()
            DURATION.labels(route).observe(seconds)
            line = {
                "request_id": uuid.uuid4().hex[:12],
                "method": request.method,
                "route": route,
                "status": status,
                "duration_ms": round(seconds * 1000, 2),
            }
            log.log(logging.ERROR if status >= 500 else logging.INFO, json.dumps(line))
