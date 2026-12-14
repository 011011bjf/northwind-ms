from tests.contract.openapi_helper import validate_response


def test_list_products_matches_contract(client, make_product):
    for name in ("Chai", "Chang"):
        make_product(name)
    response = client.get("/products")
    validate_response(response, "/products", "get")
    assert response.status_code == 200


def test_get_product_matches_contract_and_has_etag(client, make_product):
    product = make_product("Chai")
    response = client.get(f"/products/{product.product_id}")
    validate_response(response, "/products/{product_id}", "get")
    assert response.headers["ETag"] == '"1"'


def test_missing_product_matches_error_contract(client):
    response = client.get("/products/999")
    validate_response(response, "/products/{product_id}", "get")
    assert response.status_code == 404


def test_invalid_filter_matches_validation_contract(client):
    response = client.get("/products", params={"limit": 0})
    validate_response(response, "/products", "get")
    assert response.status_code == 422
