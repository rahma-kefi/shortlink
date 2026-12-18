import os
import secrets
from datetime import UTC, datetime
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator

from app.observability import LINKS, TRACER, setup

MAX_LINKS = 10_000  # the store is a plain dict, so bound its memory
STORE: dict[str, dict] = {}
app = FastAPI(title="Shortlink", version="0.1.0")
setup(app)


class LinkIn(BaseModel):
    url: str = Field(max_length=2048)

    @field_validator("url")
    @classmethod
    def plain_http_url(cls, v: str) -> str:
        parts = urlparse(v)  # raises ValueError on malformed hosts, which becomes a 422
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("url must be an absolute http(s) URL")
        if not v.isprintable() or " " in v:
            raise ValueError("url must not contain spaces or control characters")
        return v


def require_key(x_api_key: str = Header(default="")) -> None:
    key = os.environ.get("API_KEY", "")  # fail closed: no key configured, no writes
    if not key or not secrets.compare_digest(x_api_key.encode(), key.encode()):
        raise HTTPException(status_code=401, detail="invalid or missing API key")


def get_link(code: str) -> dict:
    with TRACER.start_as_current_span("store.lookup"):
        link = STORE.get(code)
    if link is None:
        raise HTTPException(status_code=404, detail="unknown code")
    return link


@app.get("/healthz")
async def healthz() -> dict:
    return {"status": "ok"}


@app.get("/readyz")
async def readyz() -> JSONResponse:
    ready = bool(os.environ.get("API_KEY"))  # a pod without its Secret must not get traffic
    return JSONResponse({"ready": ready}, status_code=200 if ready else 503)


@app.post("/links", status_code=201, dependencies=[Depends(require_key)])
async def create_link(body: LinkIn) -> dict:
    if len(STORE) >= MAX_LINKS:
        raise HTTPException(status_code=507, detail="store is full")
    code = secrets.token_urlsafe(5)
    while code in STORE:
        code = secrets.token_urlsafe(5)
    STORE[code] = {"url": body.url, "hits": 0, "created_at": datetime.now(UTC).isoformat()}
    LINKS.inc()
    return {"code": code, "url": body.url}


@app.get("/links/{code}")
async def link_stats(code: str) -> dict:
    return get_link(code)


@app.delete("/links/{code}", status_code=204, dependencies=[Depends(require_key)])
async def delete_link(code: str) -> Response:
    get_link(code)
    del STORE[code]
    return Response(status_code=204)


@app.get("/{code}")  # keep last: it matches any single path segment
async def follow(code: str) -> RedirectResponse:
    link = get_link(code)
    link["hits"] += 1
    return RedirectResponse(link["url"], status_code=307)
