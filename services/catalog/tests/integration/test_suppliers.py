import pytest


def _create(client, headers, name="Exotic Liquids", **extra):
    return client.post("/suppliers", json={"company_name": name, **extra}, headers=headers)


def test_list_paginated_and_filtered_by_country(client, make_supplier):
    make_supplier("A", country="UK")
    make_supplier("B", country="USA")
    make_supplier("C", country="UK")
    everything = client.get("/suppliers").json()
    assert everything["total"] == 3
    uk = client.get("/suppliers", params={"country": "UK"}).json()
    assert [s["company_name"] for s in uk["items"]] == ["A", "C"]
    assert uk["total"] == 2
    page = client.get("/suppliers", params={"limit": 1, "offset": 1}).json()
    assert [s["company_name"] for s in page["items"]] == ["B"]


def test_detail_and_404(client, make_supplier):
    supplier = make_supplier("Exotic Liquids", contact_name="Charlotte Cooper", country="UK")
    response = client.get(f"/suppliers/{supplier.supplier_id}")
    assert response.status_code == 200
    assert response.headers["ETag"] == '"1"'
    assert response.json()["contact_name"] == "Charlotte Cooper"
    assert client.get("/suppliers/999").status_code == 404


def test_create_201_and_minimal_payload(client, write_headers):
    response = _create(client, write_headers, "Nuevo")
    assert response.status_code == 201
    body = response.json()
    assert body["company_name"] == "Nuevo" and body["country"] is None and body["version"] == 1


def test_create_without_key_is_401(client):
    assert client.post("/suppliers", json={"company_name": "X"}).status_code == 401


@pytest.mark.parametrize(
    "payload,field",
    [
        ({"company_name": ""}, "company_name"),
        ({"company_name": "x" * 41}, "company_name"),
        ({"company_name": "A", "contact_name": "x" * 31}, "contact_name"),
        ({"company_name": "A", "contact_title": "x" * 31}, "contact_title"),
        ({"company_name": "A", "address": "x" * 61}, "address"),
        ({"company_name": "A", "city": "x" * 16}, "city"),
        ({"company_name": "A", "region": "x" * 16}, "region"),
        ({"company_name": "A", "postal_code": "x" * 11}, "postal_code"),
        ({"company_name": "A", "country": "x" * 16}, "country"),
        ({"company_name": "A", "phone": "x" * 25}, "phone"),
    ],
)
def test_invalid_fields_are_422(client, write_headers, payload, field):
    response = client.post("/suppliers", json=payload, headers=write_headers)
    assert response.status_code == 422
    assert field in {d["field"] for d in response.json()["error"]["details"]}


def test_update_contact_flow(client, write_headers, make_supplier):
    supplier = make_supplier("Exotic Liquids", contact_name="Charlotte")
    url = f"/suppliers/{supplier.supplier_id}"
    assert client.patch(url, json={"contact_name": "Nuevo"}, headers=write_headers).status_code == 428
    ok = client.patch(url, json={"contact_name": "Nuevo", "phone": "555"}, headers={**write_headers, "If-Match": '"1"'})
    assert ok.status_code == 200 and ok.headers["ETag"] == '"2"'
    assert client.get(url).json()["contact_name"] == "Nuevo"
    stale = client.patch(url, json={"contact_name": "Otro"}, headers={**write_headers, "If-Match": '"1"'})
    assert stale.status_code == 412


def test_update_can_clear_optional_but_not_company_name(client, write_headers, make_supplier):
    supplier = make_supplier("Exotic Liquids", country="UK")
    url = f"/suppliers/{supplier.supplier_id}"
    headers = {**write_headers, "If-Match": '"1"'}
    assert client.patch(url, json={"company_name": None}, headers=headers).status_code == 422
    cleared = client.patch(url, json={"country": None}, headers=headers)
    assert cleared.status_code == 200 and cleared.json()["country"] is None


def test_update_unknown_is_404_empty_is_422_no_key_is_401(client, write_headers, make_supplier):
    headers = {**write_headers, "If-Match": '"1"'}
    assert client.patch("/suppliers/999", json={"country": "UK"}, headers=headers).status_code == 404
    supplier = make_supplier("A")
    assert client.patch(f"/suppliers/{supplier.supplier_id}", json={}, headers=headers).status_code == 422
    assert client.patch(f"/suppliers/{supplier.supplier_id}", json={"country": "UK"}, headers={"If-Match": '"1"'}).status_code == 401


def test_supplier_products_are_reachable_through_product_filter(client, make_supplier, make_product):
    supplier = make_supplier("Exotic Liquids")
    other = make_supplier("Otro")
    mine = make_product("Chai", supplier=supplier)
    make_product("Ajeno", supplier=other)
    body = client.get("/products", params={"supplier_id": supplier.supplier_id}).json()
    assert [p["product_id"] for p in body["items"]] == [mine.product_id]


def test_listing_reflects_writes_immediately(client, write_headers):
    assert client.get("/suppliers").json()["total"] == 0
    _create(client, write_headers, "Nuevo")
    assert client.get("/suppliers").json()["total"] == 1


def test_id_beyond_smallint_range_is_404_not_500(client, write_headers):
    assert client.get("/suppliers/99999").status_code == 404
    response = client.patch("/suppliers/99999", json={"country": "UK"}, headers={**write_headers, "If-Match": '"1"'})
    assert response.status_code == 404
