from tests.contract.openapi_helper import validate_instance, validate_response

PAYLOAD = {"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 1, "discount": 0.1}]}


def test_create_matches_contract(client, write_headers, fake_services):
    validate_instance("OrderCreate", PAYLOAD)
    created = client.post("/orders", json=PAYLOAD, headers=write_headers)
    unauthorized = client.post("/orders", json=PAYLOAD)
    unknown_customer = client.post("/orders", json={**PAYLOAD, "customer_id": "ZZZZZ"}, headers=write_headers)
    invalid = client.post("/orders", json={"customer_id": "x", "lines": []}, headers=write_headers)
    fake_services.mode["catalog"] = "down"
    unavailable = client.post("/orders", json=PAYLOAD, headers=write_headers)
    for response, expected in ((created, 201), (unauthorized, 401), (unknown_customer, 422), (invalid, 422), (unavailable, 503)):
        validate_response(response, "/orders", "post")
        assert response.status_code == expected
    assert created.headers["Location"] == f"/orders/{created.json()['order_id']}"
    assert unavailable.headers["Retry-After"] == "5"
