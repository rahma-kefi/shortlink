"""Prometheus metrics and one JSON log line per request."""

import json
import logging
import os
import time
import uuid

from fastapi import FastAPI, Request, Response
from opentelemetry import trace
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

LINKS = Counter("links_created_total", "Short links created")
REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
DURATION = Histogram("http_request_duration_seconds", "Request duration", ["route"])
log = logging.getLogger("shortlink")
TRACER = trace.get_tracer("shortlink")


def setup_tracing(app: FastAPI) -> None:
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return  # tracing is a no-op unless an endpoint is configured
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider()  # service.name comes from OTEL_SERVICE_NAME
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app)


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
            ctx = trace.get_current_span().get_span_context()
            REQUESTS.labels(request.method, route, str(status)).inc()
            DURATION.labels(route).observe(seconds)
            line = {
                "request_id": uuid.uuid4().hex[:12],
                "trace_id": format(ctx.trace_id, "032x") if ctx.is_valid else None,
                "method": request.method,
                "route": route,
                "status": status,
                "duration_ms": round(seconds * 1000, 2),
            }
            log.log(logging.ERROR if status >= 500 else logging.INFO, json.dumps(line))

    setup_tracing(app)  # last, so its middleware wraps ours and a span is active in our log
