import httpx
from tests.conftest import BASE, KEYS

CASES = [
    ("catalog", "products", "/products", {"product_name": "Té", "supplier_id": 1, "category_id": 1}),
    ("catalog", "categories", "/categories", {"category_name": "Bebidas"}),
    ("catalog", "suppliers", "/suppliers", {"company_name": "Proveedor SA"}),
    ("customers", "customers", "/customers", {"customer_id": "ABCDE", "company_name": "Empresa"}),
]


def test_posts_carry_the_key_of_each_service(client, upstream):
    upstream.handler = lambda r: httpx.Response(201, json={"ok": True}, headers={"ETag": '"1"'})
    for service, _, path, body in CASES:
        response = client.post(f"/api/{service}{path}", json=body)
        assert response.status_code == 201
        sent = upstream.requests[-1]
        assert sent.method == "POST"
        assert str(sent.url) == f"{BASE[service]}{path}"
        assert sent.headers["x-api-key"] == KEYS[service]
        assert response.headers["etag"] == '"1"'


def test_patches_carry_the_key_and_if_match(client, upstream):
    upstream.handler = lambda r: httpx.Response(200, json={"ok": True}, headers={"ETag": '"6"'})
    targets = [
        ("catalog", "/products/7"), ("catalog", "/categories/2"), ("catalog", "/suppliers/4"), ("customers", "/customers/ABCDE"),
    ]
    for service, path in targets:
        response = client.patch(f"/api/{service}{path}", json={"phone": "1"}, headers={"If-Match": '"5"'})
        assert response.status_code == 200
        sent = upstream.requests[-1]
        assert sent.method == "PATCH"
        assert sent.headers["if-match"] == '"5"'
        assert sent.headers["x-api-key"] == KEYS[service]
        assert response.headers["etag"] == '"6"'


def test_concurrent_change_412_reaches_the_browser(client, upstream):
    body = {"error": {"code": "version_mismatch", "message": "El dato cambió."}}
    upstream.handler = lambda r: httpx.Response(412, json=body)
    response = client.patch("/api/catalog/products/7", json={"unit_price": 3}, headers={"If-Match": '"1"'})
    assert response.status_code == 412
    assert response.json() == body


def test_duplicates_409_and_validation_422_reach_the_browser(client, upstream):
    conflict = {"error": {"code": "conflict", "message": "Ya existe una categoría con ese nombre.", "details": [{"field": "category_name", "message": "Ya existe una categoría con ese nombre."}]}}
    upstream.handler = lambda r: httpx.Response(409, json=conflict)
    assert client.post("/api/catalog/categories", json={"category_name": "Bebidas"}).json() == conflict
    invalid = {"error": {"code": "validation_error", "message": "x", "details": [{"field": "company_name", "message": "Field required"}]}}
    upstream.handler = lambda r: httpx.Response(422, json=invalid)
    response = client.post("/api/customers/customers", json={})
    assert response.status_code == 422
    assert response.json() == invalid


def test_a_service_rejecting_the_key_does_not_leak_it(client, upstream):
    upstream.handler = lambda r: httpx.Response(401, json={"error": {"code": "unauthorized", "message": "Falta la clave."}})
    response = client.post("/api/catalog/categories", json={"category_name": "x"})
    assert response.status_code == 401
    assert KEYS["catalog"] not in response.text
