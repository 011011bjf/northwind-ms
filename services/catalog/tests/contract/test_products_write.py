import pytest

from tests.contract.openapi_helper import validate_response


@pytest.fixture
def refs(make_category, make_supplier):
    return {"category_id": make_category("Beverages").category_id,
            "supplier_id": make_supplier("Exotic Liquids").supplier_id}


def test_post_created_matches_contract(client, refs, write_headers):
    response = client.post("/products", json={"product_name": "Chai", **refs}, headers=write_headers)
    validate_response(response, "/products", "post")
    assert response.status_code == 201


def test_post_unauthorized_and_validation_match_contract(client, refs, write_headers):
    unauthorized = client.post("/products", json={"product_name": "Chai", **refs})
    validate_response(unauthorized, "/products", "post")
    invalid = client.post("/products", json={"product_name": "", **refs}, headers=write_headers)
    validate_response(invalid, "/products", "post")
    assert (unauthorized.status_code, invalid.status_code) == (401, 422)


def test_patch_responses_match_contract(client, make_product, write_headers):
    product = make_product("Chai")
    path = "/products/{product_id}"
    url = f"/products/{product.product_id}"
    ok = client.patch(url, json={"unit_price": 5}, headers={**write_headers, "If-Match": '"1"'})
    stale = client.patch(url, json={"unit_price": 6}, headers={**write_headers, "If-Match": '"1"'})
    missing_header = client.patch(url, json={"unit_price": 6}, headers=write_headers)
    unknown = client.patch("/products/999", json={"unit_price": 6}, headers={**write_headers, "If-Match": '"1"'})
    for response, expected in ((ok, 200), (stale, 412), (missing_header, 428), (unknown, 404)):
        validate_response(response, path, "patch")
        assert response.status_code == expected
