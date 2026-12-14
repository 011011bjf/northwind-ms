from tests.contract.openapi_helper import validate_instance, validate_response


def test_create_matches_contract(client, write_headers):
    payload = {"customer_id": "alfki", "company_name": "Alfreds", "city": "Berlin"}
    validate_instance("CustomerCreate", payload)
    created = client.post("/customers", json=payload, headers=write_headers)
    unauthorized = client.post("/customers", json=payload)
    duplicate = client.post("/customers", json=payload, headers=write_headers)
    invalid = client.post("/customers", json={"customer_id": "x", "company_name": ""}, headers=write_headers)
    for response, expected in ((created, 201), (unauthorized, 401), (duplicate, 409), (invalid, 422)):
        validate_response(response, "/customers", "post")
        assert response.status_code == expected
