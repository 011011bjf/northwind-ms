from tests.contract.openapi_helper import validate_response


def test_read_endpoints_match_contract(client, make_supplier):
    supplier = make_supplier("Exotic Liquids", country="UK")
    validate_response(client.get("/suppliers"), "/suppliers", "get")
    validate_response(client.get("/suppliers", params={"country": "UK"}), "/suppliers", "get")
    validate_response(client.get(f"/suppliers/{supplier.supplier_id}"), "/suppliers/{supplier_id}", "get")
    missing = client.get("/suppliers/999")
    validate_response(missing, "/suppliers/{supplier_id}", "get")
    assert missing.status_code == 404


def test_write_endpoints_match_contract(client, write_headers):
    created = client.post("/suppliers", json={"company_name": "Nuevo"}, headers=write_headers)
    validate_response(created, "/suppliers", "post")
    unauthorized = client.post("/suppliers", json={"company_name": "Otro"})
    validate_response(unauthorized, "/suppliers", "post")
    invalid = client.post("/suppliers", json={"company_name": ""}, headers=write_headers)
    validate_response(invalid, "/suppliers", "post")
    assert [r.status_code for r in (created, unauthorized, invalid)] == [201, 401, 422]

    url = f"/suppliers/{created.json()['supplier_id']}"
    path = "/suppliers/{supplier_id}"
    ok = client.patch(url, json={"phone": "555"}, headers={**write_headers, "If-Match": '"1"'})
    stale = client.patch(url, json={"phone": "666"}, headers={**write_headers, "If-Match": '"1"'})
    missing_header = client.patch(url, json={"phone": "666"}, headers=write_headers)
    for response, expected in ((ok, 200), (stale, 412), (missing_header, 428)):
        validate_response(response, path, "patch")
        assert response.status_code == expected
