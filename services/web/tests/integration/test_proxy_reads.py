import httpx
from tests.conftest import BASE


def test_product_filters_reach_the_catalog_untouched(client, upstream):
    upstream.handler = lambda r: httpx.Response(200, json={"items": [], "total": 0, "limit": 20, "offset": 0})
    client.get("/api/catalog/products?category_id=2&supplier_id=3&discontinued=false&limit=20&offset=40")
    assert str(upstream.requests[0].url) == (
        f"{BASE['catalog']}/products?category_id=2&supplier_id=3&discontinued=false&limit=20&offset=40"
    )


def test_customer_search_reaches_customers_untouched(client, upstream):
    upstream.handler = lambda r: httpx.Response(200, json={"items": [], "total": 0, "limit": 20, "offset": 0})
    client.get("/api/customers/customers?search=Alfred%27s&country=Germany&city=Berlin")
    assert str(upstream.requests[0].url) == f"{BASE['customers']}/customers?search=Alfred%27s&country=Germany&city=Berlin"


def test_order_filters_reach_orders_untouched(client, upstream):
    upstream.handler = lambda r: httpx.Response(200, json={"items": [], "total": 0, "limit": 20, "offset": 0})
    client.get("/api/orders/orders?customer_id=ALFKI&date_from=2026-01-01&date_to=2026-12-31")
    assert str(upstream.requests[0].url) == (
        f"{BASE['orders']}/orders?customer_id=ALFKI&date_from=2026-01-01&date_to=2026-12-31"
    )


def test_product_detail_returns_category_and_supplier_names(client, upstream):
    detail = {
        "product_id": 7,
        "product_name": "Tofu",
        "category": {"category_id": 1, "category_name": "Bebidas"},
        "supplier": {"supplier_id": 2, "company_name": "Proveedor SA"},
    }
    upstream.handler = lambda r: httpx.Response(200, json=detail, headers={"ETag": '"2"'})
    response = client.get("/api/catalog/products/7")
    assert response.json() == detail
    assert response.headers["etag"] == '"2"'


def test_a_missing_record_is_a_clear_404_from_the_service(client, upstream):
    body = {"error": {"code": "not_found", "message": "El producto no existe."}}
    upstream.handler = lambda r: httpx.Response(404, json=body)
    response = client.get("/api/catalog/products/9999")
    assert response.status_code == 404
    assert response.json() == body


def test_one_service_down_does_not_affect_the_others(client, upstream):
    def handler(request):
        if request.url.host == "customers.interno":
            raise httpx.ConnectError("caído")
        return httpx.Response(200, json={"items": [], "total": 0, "limit": 20, "offset": 0})

    upstream.handler = handler
    assert client.get("/api/customers/customers").status_code == 503
    assert client.get("/api/catalog/products").status_code == 200
    assert client.get("/api/orders/orders").status_code == 200
