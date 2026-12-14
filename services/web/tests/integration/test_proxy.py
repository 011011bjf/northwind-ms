import json
import logging

import httpx
from tests.conftest import BASE, KEYS

BROWSER_HEADERS = {
    "X-API-Key": "clave-del-navegador",
    "Cookie": "sesion=1",
    "Authorization": "Bearer robado",
    "X-Forwarded-For": "1.2.3.4",
    "Origin": "http://otro.sitio",
}


def test_get_is_forwarded_with_only_allowed_headers_and_no_key(client, upstream):
    upstream.handler = lambda r: httpx.Response(200, json={"items": []}, headers={"ETag": '"3"'})
    response = client.get("/api/catalog/products?limit=5&category_id=2", headers={**BROWSER_HEADERS, "Accept": "application/json"})
    assert response.status_code == 200
    sent = upstream.requests[0]
    assert str(sent.url) == f"{BASE['catalog']}/products?limit=5&category_id=2"
    assert "x-api-key" not in sent.headers
    for name in ("cookie", "authorization", "x-forwarded-for", "origin"):
        assert name not in sent.headers
    assert response.headers["etag"] == '"3"'
    assert response.headers["cache-control"] == "no-store"


def test_writes_add_the_key_of_the_target_service(client, upstream):
    upstream.handler = lambda r: httpx.Response(201, json={"id": 1})
    for service, path, key in (
        ("catalog", "/categories", KEYS["catalog"]),
        ("customers", "/customers", KEYS["customers"]),
        ("orders", "/orders", KEYS["orders"]),
    ):
        response = client.post(f"/api/{service}{path}", json={"a": 1}, headers=BROWSER_HEADERS)
        assert response.status_code == 201
        assert upstream.requests[-1].headers["x-api-key"] == key
        assert upstream.requests[-1].headers["content-type"] == "application/json"
        assert "cookie" not in upstream.requests[-1].headers


def test_patch_forwards_if_match_and_returns_etag(client, upstream):
    upstream.handler = lambda r: httpx.Response(200, json={"version": 4}, headers={"ETag": '"4"'})
    response = client.patch("/api/catalog/products/7", json={"unit_price": 3}, headers={"If-Match": '"3"'})
    assert response.status_code == 200
    assert upstream.requests[0].headers["if-match"] == '"3"'
    assert upstream.requests[0].headers["x-api-key"] == KEYS["catalog"]
    assert response.headers["etag"] == '"4"'


def test_location_is_rewritten_to_the_public_route(client, upstream):
    upstream.handler = lambda r: httpx.Response(201, json={"order_id": 5}, headers={"Location": "/orders/5"})
    response = client.post("/api/orders/orders", json={})
    assert response.headers["location"] == "/api/orders/orders/5"


def test_an_external_location_is_dropped(client, upstream):
    upstream.handler = lambda r: httpx.Response(201, json={}, headers={"Location": "http://interno:9/x"})
    assert "location" not in client.post("/api/orders/orders", json={}).headers


def test_writes_require_json_content_type(client, upstream):
    response = client.post("/api/catalog/categories", content=b"a=1", headers={"Content-Type": "text/plain"})
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"
    assert not upstream.requests


def test_body_over_the_limit_is_rejected(client, upstream):
    big = b'{"x": "' + b"a" * 300_000 + b'"}'
    response = client.post("/api/catalog/categories", content=big, headers={"Content-Type": "application/json"})
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
    assert not upstream.requests


def test_unlisted_route_and_method_never_reach_the_service(client, upstream):
    assert client.get("/api/catalog/health").status_code == 404
    assert client.get("/api/catalog/products/abc").status_code == 404
    deleted = client.delete("/api/catalog/products/3")
    assert deleted.status_code == 405
    assert "GET" in deleted.headers["allow"]
    assert deleted.json()["error"]["code"] == "method_not_allowed"
    assert client.get("/api/nope/products").status_code == 404
    assert not upstream.requests


def test_service_errors_are_returned_unchanged(client, upstream):
    body = {"error": {"code": "validation_error", "message": "x", "details": [{"field": "a", "message": "b"}]}}
    upstream.handler = lambda r: httpx.Response(422, json=body)
    response = client.post("/api/catalog/categories", json={})
    assert response.status_code == 422
    assert response.json() == body


def test_unreachable_service_gives_503_with_its_name_and_no_address(client, upstream):
    def boom(request):
        raise httpx.ConnectError("no route to catalog.interno:8000")

    upstream.handler = boom
    response = client.get("/api/catalog/products")
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "service_unavailable"
    assert error["service"] == "catalog"
    assert "interno" not in response.text and "8000" not in response.text


def test_timeout_gives_503(client, upstream):
    def slow(request):
        raise httpx.ReadTimeout("lento")

    upstream.handler = slow
    assert client.get("/api/orders/orders").status_code == 503


def test_non_json_upstream_answer_gives_503(client, upstream):
    upstream.handler = lambda r: httpx.Response(502, text="<html>Bad gateway nginx 10.0.0.5</html>")
    response = client.get("/api/catalog/products")
    assert response.status_code == 503
    assert "10.0.0.5" not in response.text


def test_writes_are_never_retried(client, upstream):
    def boom(request):
        raise httpx.ReadTimeout("lento")

    upstream.handler = boom
    assert client.post("/api/orders/orders", json={}).status_code == 503
    assert len(upstream.requests) == 1


def test_no_log_contains_a_write_key(client, upstream, caplog):
    caplog.set_level(logging.DEBUG)
    upstream.handler = lambda r: httpx.Response(201, json={})
    client.post("/api/catalog/categories", json={"category_name": "x"}, headers=BROWSER_HEADERS)
    client.post("/api/orders/orders", json={})
    upstream.handler = lambda r: (_ for _ in ()).throw(httpx.ConnectError("x"))
    client.get("/api/catalog/products")
    joined = "\n".join(record.getMessage() for record in caplog.records)
    for key in (*KEYS.values(), BROWSER_HEADERS["X-API-Key"]):
        assert key not in joined


def test_responses_never_carry_a_write_key(client, upstream):
    upstream.handler = lambda r: httpx.Response(200, json={"ok": True})
    response = client.post("/api/catalog/categories", json={}, headers=BROWSER_HEADERS)
    blob = json.dumps(dict(response.headers)) + response.text
    for key in KEYS.values():
        assert key not in blob


def test_no_log_contains_the_internal_service_addresses(client, upstream, caplog):
    caplog.set_level(logging.DEBUG)
    upstream.handler = lambda r: httpx.Response(200, json={"items": []})
    client.get("/api/catalog/products?limit=5")
    client.get("/api/diagnostics")
    joined = "\n".join(f"{r.name}: {r.getMessage()}" for r in caplog.records)
    assert "interno" not in joined
    assert "8000" not in joined
