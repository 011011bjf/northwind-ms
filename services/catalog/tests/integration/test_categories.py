import pytest


def _create(client, headers, name="Beverages", **extra):
    return client.post("/categories", json={"category_name": name, **extra}, headers=headers)


def test_list_is_paginated_and_ordered_by_id(client, make_category):
    for n in range(5):
        make_category(f"Cat {n}")
    body = client.get("/categories", params={"limit": 2, "offset": 1}).json()
    assert (body["total"], body["limit"], body["offset"]) == (5, 2, 1)
    assert [c["category_name"] for c in body["items"]] == ["Cat 1", "Cat 2"]


def test_list_out_of_range_page_is_empty(client, make_category):
    make_category("Only")
    assert client.get("/categories", params={"offset": 50}).json()["items"] == []


def test_detail_has_etag(client, make_category):
    category = make_category("Beverages", "Bebidas")
    response = client.get(f"/categories/{category.category_id}")
    assert response.status_code == 200
    assert response.headers["ETag"] == '"1"'
    assert response.json()["description"] == "Bebidas"


def test_unknown_category_is_404(client):
    assert client.get("/categories/999").status_code == 404


def test_create_201_with_etag(client, write_headers):
    response = _create(client, write_headers, "Seafood", description="Mar")
    assert response.status_code == 201
    assert response.headers["ETag"] == '"1"'
    assert response.json()["category_name"] == "Seafood"


def test_create_without_key_is_401(client):
    assert client.post("/categories", json={"category_name": "X"}).status_code == 401


def test_duplicate_name_is_409_on_create(client, write_headers, make_category):
    make_category("Beverages")
    response = _create(client, write_headers, "Beverages")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert client.get("/categories").json()["total"] == 1


def test_duplicate_name_is_409_on_update(client, write_headers, make_category):
    make_category("Beverages")
    other = make_category("Seafood")
    response = client.patch(
        f"/categories/{other.category_id}", json={"category_name": "Beverages"},
        headers={**write_headers, "If-Match": '"1"'},
    )
    assert response.status_code == 409


@pytest.mark.parametrize("name", ["", "   ", "x" * 16])
def test_invalid_name_is_422(client, write_headers, name):
    response = _create(client, write_headers, name)
    assert response.status_code == 422
    assert "category_name" in {d["field"] for d in response.json()["error"]["details"]}


def test_update_flow_with_versions(client, write_headers, make_category):
    category = make_category("Beverages")
    url = f"/categories/{category.category_id}"
    assert client.patch(url, json={"description": "Nueva"}, headers=write_headers).status_code == 428
    ok = client.patch(url, json={"description": "Nueva"}, headers={**write_headers, "If-Match": '"1"'})
    assert ok.status_code == 200 and ok.headers["ETag"] == '"2"'
    stale = client.patch(url, json={"description": "Otra"}, headers={**write_headers, "If-Match": '"1"'})
    assert stale.status_code == 412
    assert client.get(url).json()["description"] == "Nueva"


def test_update_unknown_is_404_and_empty_body_is_422(client, write_headers, make_category):
    headers = {**write_headers, "If-Match": '"1"'}
    assert client.patch("/categories/999", json={"description": "x"}, headers=headers).status_code == 404
    category = make_category("Beverages")
    assert client.patch(f"/categories/{category.category_id}", json={}, headers=headers).status_code == 422


def test_update_requires_key(client, make_category):
    category = make_category("Beverages")
    response = client.patch(f"/categories/{category.category_id}", json={"description": "x"}, headers={"If-Match": '"1"'})
    assert response.status_code == 401


def test_listing_reflects_writes_immediately(client, write_headers):
    assert client.get("/categories").json()["total"] == 0
    _create(client, write_headers, "Seafood")
    assert client.get("/categories").json()["total"] == 1


def test_category_write_does_not_invalidate_product_cache(client, make_product, write_headers, fake_redis):
    make_product("Chai")
    client.get("/products")
    keys_before = {k for k in fake_redis.keys("catalog:list:products:*")}
    _create(client, write_headers, "Nueva")
    assert fake_redis.get("catalog:gen:products") is None
    assert {k for k in fake_redis.keys("catalog:list:products:*")} == keys_before


def test_id_beyond_smallint_range_is_404_not_500(client, write_headers):
    assert client.get("/categories/99999").status_code == 404
    response = client.patch("/categories/99999", json={"description": "x"}, headers={**write_headers, "If-Match": '"1"'})
    assert response.status_code == 404
