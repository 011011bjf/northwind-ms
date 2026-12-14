import fakeredis
import redis

from app.cache import ListCache


def _ids(response):
    return [item["product_id"] for item in response.json()["items"]]


def test_lists_products_with_pagination_metadata(client, make_product):
    for n in range(5):
        make_product(f"Prod {n}")
    body = client.get("/products", params={"limit": 2, "offset": 0}).json()
    assert (body["total"], body["limit"], body["offset"]) == (5, 2, 0)
    assert len(body["items"]) == 2


def test_default_page_size_is_20(client, make_product):
    for n in range(3):
        make_product(f"Prod {n}")
    assert client.get("/products").json()["limit"] == 20


def test_orders_by_product_id_and_pages_do_not_overlap(client, make_product):
    for n in range(7):
        make_product(f"Prod {n}")
    seen = []
    for offset in (0, 3, 6):
        seen += _ids(client.get("/products", params={"limit": 3, "offset": offset}))
    assert seen == sorted(seen)
    assert len(seen) == len(set(seen)) == 7


def test_page_out_of_range_is_empty_list_not_error(client, make_product):
    make_product("Chai")
    response = client.get("/products", params={"offset": 500})
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 1


def test_empty_catalog(client):
    body = client.get("/products").json()
    assert body == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_limit_bounds_are_validated(client):
    for limit in (0, 101, -1):
        response = client.get("/products", params={"limit": limit})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"
    assert client.get("/products", params={"offset": -1}).status_code == 422


def test_filters_by_category_supplier_and_discontinued(client, make_category, make_supplier, make_product):
    cat_a, cat_b = make_category("Cat A"), make_category("Cat B")
    sup_a, sup_b = make_supplier("Sup A"), make_supplier("Sup B")
    p1 = make_product("P1", category=cat_a, supplier=sup_a)
    p2 = make_product("P2", category=cat_b, supplier=sup_a)
    p3 = make_product("P3", category=cat_b, supplier=sup_b, discontinued=True)

    by_cat = client.get("/products", params={"category_id": cat_b.category_id})
    assert _ids(by_cat) == [p2.product_id, p3.product_id]
    by_sup = client.get("/products", params={"supplier_id": sup_a.supplier_id})
    assert _ids(by_sup) == [p1.product_id, p2.product_id]
    disc = client.get("/products", params={"discontinued": "true"})
    assert _ids(disc) == [p3.product_id]
    active = client.get("/products", params={"discontinued": "false"})
    assert _ids(active) == [p1.product_id, p2.product_id]
    combined = client.get(
        "/products", params={"category_id": cat_b.category_id, "supplier_id": sup_a.supplier_id}
    )
    assert _ids(combined) == [p2.product_id]


def test_total_respects_filters(client, make_category, make_product):
    cat = make_category("Only")
    make_product("A", category=cat)
    make_product("B")
    body = client.get("/products", params={"category_id": cat.category_id, "limit": 1}).json()
    assert body["total"] == 1


def test_detail_includes_category_supplier_and_etag(client, make_category, make_supplier, make_product):
    cat, sup = make_category("Beverages"), make_supplier("Exotic Liquids", country="UK")
    product = make_product("Chai", category=cat, supplier=sup, unit_price=18, units_in_stock=39)
    response = client.get(f"/products/{product.product_id}")
    assert response.status_code == 200
    assert response.headers["ETag"] == '"1"'
    body = response.json()
    assert body["product_name"] == "Chai"
    assert body["unit_price"] == 18.0
    assert body["version"] == 1
    assert body["category"]["category_name"] == "Beverages"
    assert body["supplier"]["company_name"] == "Exotic Liquids"


def test_discontinued_product_is_still_readable_by_id(client, make_product):
    product = make_product("Old", discontinued=True)
    body = client.get(f"/products/{product.product_id}").json()
    assert body["discontinued"] is True


def test_unknown_product_is_404_with_clear_message(client):
    response = client.get("/products/12345")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert "12345" in error["message"]


def test_non_numeric_id_is_422(client):
    assert client.get("/products/abc").status_code == 422


def test_second_listing_is_served_from_cache(app, client, make_product, db_session, fake_redis):
    make_product("Chai")
    first = client.get("/products").json()
    # Cambio directo en la base de datos, sin pasar por la API (no invalida la caché)
    from sqlalchemy import text

    db_session.execute(text("DELETE FROM catalog.products"))
    db_session.commit()
    second = client.get("/products").json()
    assert second == first
    assert any(k.startswith("catalog:list:products:") for k in fake_redis.keys("*"))


def test_listing_still_works_when_redis_is_down(settings, make_product):
    from fastapi.testclient import TestClient

    from app.main import create_app

    class Down:
        def __getattr__(self, name):
            def fail(*a, **k):
                raise redis.ConnectionError("down")

            return fail

    make_product("Chai")
    with TestClient(create_app(settings, ListCache(Down(), 30))) as client:
        response = client.get("/products")
    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_id_beyond_smallint_range_is_404_not_500(client):
    for product_id in (32768, 99999, 2147483648):
        response = client.get(f"/products/{product_id}")
        assert response.status_code == 404, product_id
        assert response.json()["error"]["code"] == "not_found"


def test_filter_beyond_smallint_range_is_422_not_500(client):
    for name in ("category_id", "supplier_id"):
        response = client.get("/products", params={name: 99999})
        assert response.status_code == 422
        assert name in {d["field"] for d in response.json()["error"]["details"]}
