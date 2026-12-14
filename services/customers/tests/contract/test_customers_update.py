from tests.contract.openapi_helper import validate_instance, validate_response

PATH = "/customers/{customer_id}"


def test_update_matches_contract(client, write_headers, make_customer):
    make_customer("ALFKI", "Alfreds")
    validate_instance("CustomerUpdate", {"phone": "555"})
    base = {**write_headers, "If-Match": '"1"'}
    ok = client.patch("/customers/ALFKI", json={"phone": "555"}, headers=base)
    stale = client.patch("/customers/ALFKI", json={"phone": "666"}, headers=base)
    no_header = client.patch("/customers/ALFKI", json={"phone": "666"}, headers=write_headers)
    unauthorized = client.patch("/customers/ALFKI", json={"phone": "1"}, headers={"If-Match": '"2"'})
    missing = client.patch("/customers/ZZZZZ", json={"phone": "1"}, headers=base)
    invalid = client.patch("/customers/ALFKI", json={"customer_id": "OTRO1"}, headers={**write_headers, "If-Match": '"2"'})
    for response, expected in ((ok, 200), (stale, 412), (no_header, 428), (unauthorized, 401), (missing, 404), (invalid, 422)):
        validate_response(response, PATH, "patch")
        assert response.status_code == expected
