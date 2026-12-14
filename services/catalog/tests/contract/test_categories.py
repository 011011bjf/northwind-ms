from tests.contract.openapi_helper import validate_response


def test_read_endpoints_match_contract(client, make_category):
    category = make_category("Beverages")
    validate_response(client.get("/categories"), "/categories", "get")
    validate_response(client.get(f"/categories/{category.category_id}"), "/categories/{category_id}", "get")
    missing = client.get("/categories/999")
    validate_response(missing, "/categories/{category_id}", "get")
    assert missing.status_code == 404


def test_write_endpoints_match_contract(client, write_headers, make_category):
    created = client.post("/categories", json={"category_name": "Seafood"}, headers=write_headers)
    validate_response(created, "/categories", "post")
    duplicate = client.post("/categories", json={"category_name": "Seafood"}, headers=write_headers)
    validate_response(duplicate, "/categories", "post")
    unauthorized = client.post("/categories", json={"category_name": "Otra"})
    validate_response(unauthorized, "/categories", "post")
    invalid = client.post("/categories", json={"category_name": ""}, headers=write_headers)
    validate_response(invalid, "/categories", "post")
    assert [r.status_code for r in (created, duplicate, unauthorized, invalid)] == [201, 409, 401, 422]

    url = f"/categories/{created.json()['category_id']}"
    path = "/categories/{category_id}"
    ok = client.patch(url, json={"description": "x"}, headers={**write_headers, "If-Match": '"1"'})
    stale = client.patch(url, json={"description": "y"}, headers={**write_headers, "If-Match": '"1"'})
    missing_header = client.patch(url, json={"description": "y"}, headers=write_headers)
    for response, expected in ((ok, 200), (stale, 412), (missing_header, 428)):
        validate_response(response, path, "patch")
        assert response.status_code == expected
