import time

import httpx
from app.main import create_app
from fastapi.testclient import TestClient
from tests.conftest import BASE, KEYS, Upstream, make_settings


def healthy(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/health":
        return httpx.Response(200, json={"status": "ok"})
    return httpx.Response(200, json={"status": "ok", "database": "ok", "cache": "ok"})


def services_by_name(response) -> dict:
    return {item["name"]: item for item in response.json()["services"]}


def test_healthy_services_report_status_latency_and_checks(client, upstream):
    upstream.handler = healthy
    response = client.get("/api/diagnostics")
    assert response.status_code == 200
    services = services_by_name(response)
    assert list(services) == ["catalog", "customers", "orders"]
    for item in services.values():
        assert item["live"] is True
        assert item["ready"] is True
        assert isinstance(item["latency_ms"], int)
        assert item["checks"] == {"database": "ok", "cache": "ok"}
    assert response.headers["cache-control"] == "no-store"


def test_degraded_cache_is_reported_without_failing_the_service(client, upstream):
    def handler(request):
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(200, json={"status": "ok", "database": "ok", "cache": "degraded"})

    upstream.handler = handler
    item = services_by_name(client.get("/api/diagnostics"))["catalog"]
    assert item["ready"] is True
    assert item["checks"]["cache"] == "degraded"


def test_a_stopped_service_does_not_affect_the_others(client, upstream):
    def handler(request):
        if request.url.host == "customers.interno":
            raise httpx.ConnectError("caído")
        return healthy(request)

    upstream.handler = handler
    services = services_by_name(client.get("/api/diagnostics"))
    assert services["customers"] == {
        "name": "customers", "public_url": None, "live": False, "ready": False, "latency_ms": None, "checks": {},
    }
    assert services["catalog"]["live"] and services["catalog"]["ready"]
    assert services["orders"]["live"] and services["orders"]["ready"]


def test_alive_but_not_ready_is_not_ready(client, upstream):
    def handler(request):
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(503, json={"error": {"code": "database_unavailable", "message": "x"}})

    upstream.handler = handler
    item = services_by_name(client.get("/api/diagnostics"))["orders"]
    assert item["live"] is True
    assert item["ready"] is False
    assert item["checks"] == {}


def test_ready_is_never_true_when_live_is_false(client, upstream):
    def handler(request):
        if request.url.path == "/health":
            return httpx.Response(500, json={"status": "error"})
        return httpx.Response(200, json={"status": "ok", "database": "ok"})

    upstream.handler = handler
    item = services_by_name(client.get("/api/diagnostics"))["catalog"]
    assert item["live"] is False
    assert item["ready"] is False
    assert item["latency_ms"] is None


def test_slow_services_are_cut_at_the_timeout_in_parallel():
    class SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            import asyncio

            await asyncio.sleep(5)
            return httpx.Response(200, json={})

    app = create_app(make_settings(upstream_timeout_seconds=0.3), transport=SlowTransport())
    with TestClient(app) as slow_client:
        started = time.perf_counter()
        response = slow_client.get("/api/diagnostics")
        elapsed = time.perf_counter() - started
    assert elapsed < 1.5, "las seis consultas deben ir en paralelo y respetar el tiempo máximo"
    assert all(not item["live"] for item in response.json()["services"])


def test_internal_addresses_and_keys_never_appear(client, upstream):
    upstream.handler = healthy
    text = client.get("/api/diagnostics").text
    for service in BASE.values():
        assert service not in text
    assert "interno" not in text
    for key in KEYS.values():
        assert key not in text


def test_public_url_is_shown_only_when_configured():
    upstream = Upstream()
    upstream.handler = healthy
    settings = make_settings(catalog_public_url="http://catalogo.ejemplo.local:8000")
    app = create_app(settings, transport=httpx.MockTransport(upstream))
    with TestClient(app) as test_client:
        services = services_by_name(test_client.get("/api/diagnostics"))
    assert services["catalog"]["public_url"] == "http://catalogo.ejemplo.local:8000"
    assert services["customers"]["public_url"] is None


def test_diagnostics_only_reads_health_endpoints(client, upstream):
    upstream.handler = healthy
    client.get("/api/diagnostics")
    assert {(r.method, r.url.path) for r in upstream.requests} == {("GET", "/health"), ("GET", "/health/ready")}
    assert all("x-api-key" not in r.headers for r in upstream.requests)
