from tests.contract.openapi_helper import validate_response


def test_read_endpoints_match_contract(client, make_customer):
    make_customer("ALFKI", "Alfreds Futterkiste", country="Germany", city="Berlin")
    validate_response(client.get("/customers"), "/customers", "get")
    validate_response(
        client.get("/customers", params={"country": "germany", "city": "berlin", "search": "alf"}),
        "/customers",
        "get",
    )
    detail = client.get("/customers/ALFKI")
    validate_response(detail, "/customers/{customer_id}", "get")
    missing = client.get("/customers/ZZZZZ")
    validate_response(missing, "/customers/{customer_id}", "get")
    invalid = client.get("/customers", params={"limit": 0})
    validate_response(invalid, "/customers", "get")
    assert [detail.status_code, missing.status_code, invalid.status_code] == [200, 404, 422]
