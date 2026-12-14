from tests.contract.openapi_helper import validate_response


def test_read_endpoints_match_contract(client, make_order):
    number = make_order("VINET", lines=[(1, "10.00", 2, "0.1"), (2, "5.00", 1, "0")]).order_id
    validate_response(client.get("/orders"), "/orders", "get")
    validate_response(
        client.get("/orders", params={"customer_id": "vinet", "date_from": "1990-01-01", "date_to": "2999-12-31"}),
        "/orders",
        "get",
    )
    detail = client.get(f"/orders/{number}")
    validate_response(detail, "/orders/{order_id}", "get")
    missing = client.get("/orders/999999")
    validate_response(missing, "/orders/{order_id}", "get")
    invalid = client.get("/orders", params={"limit": 0})
    validate_response(invalid, "/orders", "get")
    bad_number = client.get("/orders/abc")
    validate_response(bad_number, "/orders/{order_id}", "get")
    assert [r.status_code for r in (detail, missing, invalid, bad_number)] == [200, 404, 422, 422]
