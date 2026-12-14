import httpx
from tests.conftest import BASE, KEYS

ORDER = {"customer_id": "ALFKI", "lines": [{"product_id": 1, "quantity": 2, "discount": 0.1}]}


def test_order_creation_carries_the_orders_key_and_rewrites_location(client, upstream):
    created = {"order_id": 11078, "total_amount": 36.0, "lines": []}
    upstream.handler = lambda r: httpx.Response(201, json=created, headers={"Location": "/orders/11078"})
    response = client.post("/api/orders/orders", json=ORDER)
    assert response.status_code == 201
    assert response.json() == created
    assert response.headers["location"] == "/api/orders/orders/11078"
    sent = upstream.requests[0]
    assert str(sent.url) == f"{BASE['orders']}/orders"
    assert sent.headers["x-api-key"] == KEYS["orders"]
    assert sent.read() == httpx.Request("POST", "http://x", json=ORDER).read()


def test_line_validation_errors_reach_the_browser_with_their_line_field(client, upstream):
    body = {
        "error": {
            "code": "validation_error",
            "message": "Los datos enviados no son válidos.",
            "details": [
                {"field": "lines.1.product_id", "message": "El producto está descontinuado y no se puede pedir."},
                {"field": "customer_id", "message": "El cliente indicado no existe."},
            ],
        }
    }
    upstream.handler = lambda r: httpx.Response(422, json=body)
    response = client.post("/api/orders/orders", json=ORDER)
    assert response.status_code == 422
    assert response.json() == body


def test_a_dependency_down_503_from_orders_reaches_the_browser(client, upstream):
    body = {"error": {"code": "dependency_unavailable", "message": "El servicio de clientes no responde."}}
    upstream.handler = lambda r: httpx.Response(503, json=body, headers={"Retry-After": "5"})
    response = client.post("/api/orders/orders", json=ORDER)
    assert response.status_code == 503
    assert response.json() == body
    assert len(upstream.requests) == 1


def test_no_retry_after_a_failure(client, upstream):
    def boom(request):
        raise httpx.ReadTimeout("lento")

    upstream.handler = boom
    response = client.post("/api/orders/orders", json=ORDER)
    assert response.status_code == 503
    assert response.json()["error"]["service"] == "orders"
    assert len(upstream.requests) == 1


def test_orders_cannot_be_edited_or_deleted_through_web(client, upstream):
    assert client.patch("/api/orders/orders/5", json={}).status_code == 405
    assert client.delete("/api/orders/orders/5").status_code == 405
    assert not upstream.requests
