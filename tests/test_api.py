import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry import trace
from prometheus_client import REGISTRY

from app import main
from app.observability import setup_tracing

KEY = {"X-API-Key": "test-key"}


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    monkeypatch.setenv("API_KEY", "test-key")
    main.STORE.clear()
    yield
    main.STORE.clear()


@pytest.fixture
def client():
    return TestClient(main.app, follow_redirects=False)


def create(client, url="https://example.com/path?q=1"):
    r = client.post("/links", json={"url": url}, headers=KEY)
    assert r.status_code == 201, r.text
    return r.json()["code"]


def test_create_then_redirect(client):
    code = create(client)
    r = client.get(f"/{code}")
    assert r.status_code == 307
    assert r.headers["location"] == "https://example.com/path?q=1"


def test_stats_count_hits(client):
    code = create(client)
    client.get(f"/{code}")
    client.get(f"/{code}")
    stats = client.get(f"/links/{code}").json()
    assert stats["hits"] == 2
    assert stats["url"] == "https://example.com/path?q=1"
    assert stats["created_at"]


def test_create_requires_key(client):
    r = client.post("/links", json={"url": "https://example.com"})
    assert r.status_code == 401


def test_wrong_key_is_rejected(client):
    r = client.post("/links", json={"url": "https://example.com"}, headers={"X-API-Key": "nope"})
    assert r.status_code == 401


def test_no_key_configured_blocks_writes(client, monkeypatch):
    monkeypatch.delenv("API_KEY")
    r = client.post("/links", json={"url": "https://example.com"}, headers={"X-API-Key": ""})
    assert r.status_code == 401


@pytest.mark.parametrize(
    "bad_url",
    [
        "javascript:alert(1)",
        "ftp://example.com/file",
        "file:///etc/passwd",
        "//example.com",
        "not a url",
        "http://",
        "http://exa mple.com",
        "http://example.com/\r\nSet-Cookie: x=1",
    ],
)
def test_rejects_non_http_or_malformed_urls(client, bad_url):
    r = client.post("/links", json={"url": bad_url}, headers=KEY)
    assert r.status_code == 422


def test_url_length_limit(client):
    base = "https://example.com/"
    ok = base + "a" * (2048 - len(base))
    too_long = base + "a" * (2049 - len(base))
    assert client.post("/links", json={"url": ok}, headers=KEY).status_code == 201
    assert client.post("/links", json={"url": too_long}, headers=KEY).status_code == 422


def test_unknown_code_is_404(client):
    assert client.get("/doesnotexist").status_code == 404
    assert client.get("/links/doesnotexist").status_code == 404


def test_delete_requires_key_and_removes(client):
    code = create(client)
    assert client.delete(f"/links/{code}").status_code == 401
    assert client.delete(f"/links/{code}", headers=KEY).status_code == 204
    assert client.get(f"/{code}").status_code == 404


def test_health_and_readiness(client, monkeypatch):
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200
    monkeypatch.delenv("API_KEY")
    assert client.get("/readyz").status_code == 503


def test_store_is_bounded(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_LINKS", 1)
    create(client)
    r = client.post("/links", json={"url": "https://example.org"}, headers=KEY)
    assert r.status_code == 507


def test_metrics_use_route_template(client):
    code = create(client)
    client.get(f"/{code}")
    body = client.get("/metrics").text
    assert 'route="/{code}"' in body
    assert code not in body


def count(name, **labels):
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_one_request_is_counted_once(client):
    labels = {"method": "GET", "route": "/healthz", "status": "200"}
    before = count("http_requests_total", **labels)
    client.get("/healthz")
    assert count("http_requests_total", **labels) - before == 1


def test_created_link_is_counted_once(client):
    before = count("links_created_total")
    create(client)
    assert count("links_created_total") - before == 1


def test_log_line_has_trace_id_key(client, caplog):
    with caplog.at_level("INFO", logger="shortlink"):
        client.get("/healthz")
    assert any('"trace_id"' in r.getMessage() for r in caplog.records)


def test_tracing_is_enabled_by_endpoint(monkeypatch):
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SpanExportResult

    monkeypatch.setattr(OTLPSpanExporter, "export", lambda self, spans: SpanExportResult.SUCCESS)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318")
    setup_tracing(FastAPI())
    provider = trace.get_tracer_provider()
    assert isinstance(provider, TracerProvider)
    provider.shutdown()
