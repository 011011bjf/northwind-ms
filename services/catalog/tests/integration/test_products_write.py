import pytest
from sqlalchemy import func, select

from app.models import Product


@pytest.fixture
def refs(make_category, make_supplier):
    return {"category_id": make_category("Beverages").category_id,
            "supplier_id": make_supplier("Exotic Liquids").supplier_id}


def _payload(refs, **overrides):
    return {"product_name": "Chai", **refs, "unit_price": 18.5, "units_in_stock": 39, **overrides}


def _count(db_session):
    return db_session.scalar(select(func.count()).select_from(Product))


# ---------- Autenticación (FR-010) ----------


def test_create_without_key_is_401_and_creates_nothing(client, refs, db_session):
    response = client.post("/products", json=_payload(refs))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert _count(db_session) == 0


def test_create_with_invalid_key_is_401(client, refs, db_session):
    response = client.post("/products", json=_payload(refs), headers={"X-API-Key": "mala"})
    assert response.status_code == 401
    assert _count(db_session) == 0


def test_unauthorized_wins_over_validation_errors(client):
    assert client.post("/products", json={"nope": 1}).status_code == 401


def test_unauthorized_wins_even_over_a_malformed_body(client, write_headers):
    malformed = {"Content-Type": "application/json"}
    assert client.post("/products", content="{no es json", headers=malformed).status_code == 401
    assert client.post("/categories", content="{no es json", headers=malformed).status_code == 401
    assert client.patch("/suppliers/1", content="{no es json", headers=malformed).status_code == 401
    assert client.post("/products", content="{no es json", headers={**malformed, **write_headers}).status_code == 422


def test_update_without_key_is_401_and_changes_nothing(client, make_product, db_session):
    product = make_product("Chai")
    response = client.patch(f"/products/{product.product_id}", json={"unit_price": 99}, headers={"If-Match": '"1"'})
    assert response.status_code == 401
    db_session.refresh(product)
    assert product.version == 1


def test_reads_do_not_need_a_key(client, make_product):
    make_product("Chai")
    assert client.get("/products").status_code == 200


# ---------- Creación (FR-003) ----------


def test_create_returns_201_with_etag_and_defaults(client, refs, write_headers):
    response = client.post("/products", json={"product_name": "Chai", **refs}, headers=write_headers)
    assert response.status_code == 201
    assert response.headers["ETag"] == '"1"'
    body = response.json()
    assert body["product_id"] >= 1
    assert body["version"] == 1
    assert (body["unit_price"], body["units_in_stock"], body["units_on_order"], body["reorder_level"]) == (0.0, 0, 0, 0)
    assert body["discontinued"] is False


def test_created_product_is_readable(client, refs, write_headers):
    created = client.post("/products", json=_payload(refs), headers=write_headers).json()
    detail = client.get(f"/products/{created['product_id']}").json()
    assert detail["product_name"] == "Chai"
    assert detail["unit_price"] == 18.5
    assert detail["category"]["category_name"] == "Beverages"


def test_name_is_trimmed(client, refs, write_headers):
    body = client.post("/products", json=_payload(refs, product_name="  Chai  "), headers=write_headers).json()
    assert body["product_name"] == "Chai"


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"unit_price": -1}, "unit_price"),
        ({"units_in_stock": -1}, "units_in_stock"),
        ({"units_on_order": -5}, "units_on_order"),
        ({"reorder_level": -1}, "reorder_level"),
        ({"unit_price": 100000000}, "unit_price"),
        ({"unit_price": 1.999}, "unit_price"),
        ({"units_in_stock": 32768}, "units_in_stock"),
        ({"units_on_order": 99999}, "units_on_order"),
        ({"reorder_level": 40000}, "reorder_level"),
        ({"supplier_id": 40000}, "supplier_id"),
        ({"category_id": 0}, "category_id"),
        ({"product_name": ""}, "product_name"),
        ({"product_name": "   "}, "product_name"),
        ({"product_name": "x" * 41}, "product_name"),
        ({"quantity_per_unit": "x" * 21}, "quantity_per_unit"),
        ({"discontinued": "quizas"}, "discontinued"),
    ],
)
def test_invalid_values_are_422_never_500(client, refs, write_headers, db_session, overrides, field):
    response = client.post("/products", json=_payload(refs, **overrides), headers=write_headers)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert field in {d["field"] for d in error["details"]}
    assert _count(db_session) == 0


def test_every_invalid_field_is_reported_at_once(client, refs, write_headers):
    response = client.post(
        "/products", json={"product_name": "", **refs, "unit_price": -1, "units_in_stock": -1}, headers=write_headers
    )
    fields = {d["field"] for d in response.json()["error"]["details"]}
    assert {"product_name", "unit_price", "units_in_stock"} <= fields


def test_missing_required_fields_are_reported(client, write_headers):
    response = client.post("/products", json={}, headers=write_headers)
    fields = {d["field"] for d in response.json()["error"]["details"]}
    assert {"product_name", "supplier_id", "category_id"} <= fields


def test_unknown_field_is_rejected(client, refs, write_headers):
    response = client.post("/products", json=_payload(refs, unit_prise=3), headers=write_headers)
    assert response.status_code == 422


def test_unknown_category_is_rejected_with_field(client, refs, write_headers, db_session):
    response = client.post("/products", json=_payload(refs, category_id=999), headers=write_headers)
    assert response.status_code == 422
    assert "category_id" in {d["field"] for d in response.json()["error"]["details"]}
    assert _count(db_session) == 0


def test_unknown_supplier_is_rejected_with_field(client, refs, write_headers):
    response = client.post("/products", json=_payload(refs, supplier_id=999), headers=write_headers)
    assert response.status_code == 422
    assert "supplier_id" in {d["field"] for d in response.json()["error"]["details"]}


def test_malformed_json_is_422(client, write_headers):
    response = client.post("/products", content="{no es json", headers={**write_headers, "Content-Type": "application/json"})
    assert response.status_code == 422


# ---------- Actualización (FR-004, FR-011) ----------


def test_patch_without_if_match_is_428(client, make_product, write_headers):
    product = make_product("Chai")
    response = client.patch(f"/products/{product.product_id}", json={"unit_price": 20}, headers=write_headers)
    assert response.status_code == 428
    assert response.json()["error"]["code"] == "precondition_required"


def test_patch_with_current_version_updates_and_bumps_version(client, make_product, write_headers):
    product = make_product("Chai", unit_price=18)
    response = client.patch(
        f"/products/{product.product_id}",
        json={"unit_price": 20.25, "units_in_stock": 5},
        headers={**write_headers, "If-Match": '"1"'},
    )
    assert response.status_code == 200
    assert response.headers["ETag"] == '"2"'
    body = response.json()
    assert (body["unit_price"], body["units_in_stock"], body["version"], body["product_name"]) == (20.25, 5, 2, "Chai")
    again = client.get(f"/products/{product.product_id}")
    assert again.headers["ETag"] == '"2"' and again.json()["unit_price"] == 20.25


def test_patch_with_stale_version_is_412_and_does_not_overwrite(client, make_product, write_headers):
    product = make_product("Chai", unit_price=18)
    url = f"/products/{product.product_id}"
    first = client.patch(url, json={"unit_price": 20}, headers={**write_headers, "If-Match": '"1"'})
    assert first.status_code == 200
    second = client.patch(url, json={"unit_price": 99}, headers={**write_headers, "If-Match": '"1"'})
    assert second.status_code == 412
    assert second.json()["error"]["code"] == "version_mismatch"
    assert client.get(url).json()["unit_price"] == 20


def test_patch_accepts_etag_exactly_as_returned_by_get(client, make_product, write_headers):
    product = make_product("Chai")
    url = f"/products/{product.product_id}"
    etag = client.get(url).headers["ETag"]
    assert client.patch(url, json={"discontinued": True}, headers={**write_headers, "If-Match": etag}).status_code == 200


def test_patch_malformed_if_match_is_412(client, make_product, write_headers):
    product = make_product("Chai")
    response = client.patch(f"/products/{product.product_id}", json={"unit_price": 1}, headers={**write_headers, "If-Match": "abc"})
    assert response.status_code == 412


def test_patch_unknown_product_is_404(client, write_headers):
    response = client.patch("/products/999", json={"unit_price": 1}, headers={**write_headers, "If-Match": '"1"'})
    assert response.status_code == 404


def test_patch_empty_body_is_422(client, make_product, write_headers):
    product = make_product("Chai")
    response = client.patch(f"/products/{product.product_id}", json={}, headers={**write_headers, "If-Match": '"1"'})
    assert response.status_code == 422


def test_patch_null_for_required_field_is_422(client, make_product, write_headers):
    product = make_product("Chai")
    response = client.patch(f"/products/{product.product_id}", json={"product_name": None}, headers={**write_headers, "If-Match": '"1"'})
    assert response.status_code == 422


def test_patch_applies_same_validations_as_create(client, make_product, write_headers):
    product = make_product("Chai")
    headers = {**write_headers, "If-Match": '"1"'}
    for body in ({"unit_price": -1}, {"units_in_stock": 32768}, {"product_name": ""}):
        assert client.patch(f"/products/{product.product_id}", json=body, headers=headers).status_code == 422


def test_patch_to_unknown_category_is_422_and_keeps_version(client, make_product, write_headers, db_session):
    product = make_product("Chai")
    response = client.patch(
        f"/products/{product.product_id}", json={"category_id": 999}, headers={**write_headers, "If-Match": '"1"'}
    )
    assert response.status_code == 422
    assert "category_id" in {d["field"] for d in response.json()["error"]["details"]}
    db_session.refresh(product)
    assert product.version == 1


def test_discontinuing_keeps_product_readable(client, make_product, write_headers):
    product = make_product("Chai")
    url = f"/products/{product.product_id}"
    client.patch(url, json={"discontinued": True}, headers={**write_headers, "If-Match": '"1"'})
    assert client.get(url).json()["discontinued"] is True


# ---------- Caché tras escribir ----------


def test_listing_reflects_writes_immediately(client, refs, write_headers):
    assert client.get("/products").json()["total"] == 0  # llena la caché
    created = client.post("/products", json=_payload(refs), headers=write_headers).json()
    after_create = client.get("/products").json()
    assert after_create["total"] == 1
    client.patch(
        f"/products/{created['product_id']}", json={"unit_price": 77}, headers={**write_headers, "If-Match": '"1"'}
    )
    assert client.get("/products").json()["items"][0]["unit_price"] == 77


def test_patch_id_beyond_smallint_range_is_404_not_500(client, write_headers):
    response = client.patch("/products/99999", json={"unit_price": 1}, headers={**write_headers, "If-Match": '"1"'})
    assert response.status_code == 404
