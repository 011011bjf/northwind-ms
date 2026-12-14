import threading

import pytest

IF_MATCH = {"If-Match": '"1"'}


@pytest.fixture
def customer(make_customer):
    return make_customer("ALFKI", "Alfreds Futterkiste", city="Berlin", phone="030", region="Mitte")


def _patch(client, headers, body, code="ALFKI", if_match='"1"'):
    extra = {"If-Match": if_match} if if_match is not None else {}
    return client.patch(f"/customers/{code}", json=body, headers={**headers, **extra})


def test_update_requires_the_write_key(client, customer):
    assert client.patch("/customers/ALFKI", json={"phone": "x"}, headers=IF_MATCH).status_code == 401
    bad = {"X-API-Key": "mala", **IF_MATCH}
    assert client.patch("/customers/ALFKI", json={"phone": "x"}, headers=bad).status_code == 401
    assert client.get("/customers/ALFKI").json()["phone"] == "030"


def test_missing_if_match_is_428(client, write_headers, customer):
    assert _patch(client, write_headers, {"phone": "x"}, if_match=None).status_code == 428
    assert client.get("/customers/ALFKI").json()["version"] == 1


def test_update_increments_the_version_and_keeps_the_other_fields(client, write_headers, customer):
    response = _patch(client, write_headers, {"phone": "999"})
    assert response.status_code == 200
    assert response.headers["ETag"] == '"2"'
    body = response.json()
    assert body["version"] == 2 and body["phone"] == "999"
    assert body["city"] == "Berlin" and body["region"] == "Mitte" and body["company_name"] == "Alfreds Futterkiste"


def test_stale_or_malformed_version_is_412_without_changes(client, write_headers, customer):
    assert _patch(client, write_headers, {"phone": "a"}).status_code == 200
    for stale in ('"1"', '"99"', "abc", '"x"'):
        response = _patch(client, write_headers, {"phone": "b"}, if_match=stale)
        assert response.status_code == 412
        assert response.json()["error"]["code"] == "version_mismatch"
    assert client.get("/customers/ALFKI").json()["phone"] == "a"


def test_unknown_customer_is_404(client, write_headers):
    for code in ("ZZZZZ", "ab"):
        assert _patch(client, write_headers, {"phone": "x"}, code=code).status_code == 404


def test_code_is_case_insensitive_in_the_url(client, write_headers, customer):
    assert _patch(client, write_headers, {"phone": "x"}, code="alfki").status_code == 200


def test_sending_the_code_is_rejected(client, write_headers, customer):
    for body in ({"customer_id": "OTRO1"}, {"customer_id": "ALFKI", "phone": "x"}):
        response = _patch(client, write_headers, body)
        assert response.status_code == 422
        assert "customer_id" in {d["field"] for d in response.json()["error"]["details"]}
    assert client.get("/customers/ALFKI").json()["version"] == 1


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"company_name": ""},
        {"company_name": "   "},
        {"company_name": None},
        {"company_name": "x" * 41},
        {"contact_name": "x" * 31},
        {"address": "x" * 61},
        {"city": "x" * 16},
        {"postal_code": "x" * 11},
        {"phone": "x" * 25},
        {"version": 3},
        {"fax": "1"},
    ],
)
def test_invalid_updates_are_422_and_change_nothing(client, write_headers, customer, body):
    response = _patch(client, write_headers, body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert client.get("/customers/ALFKI").json()["version"] == 1


def test_blank_text_clears_an_optional_field_and_null_too(client, write_headers, customer):
    response = _patch(client, write_headers, {"phone": "   ", "region": None})
    assert response.status_code == 200
    body = response.json()
    assert body["phone"] is None and body["region"] is None and body["city"] == "Berlin"


def test_two_updates_from_the_same_version_leave_exactly_one(client, write_headers, customer):
    barrier = threading.Barrier(6)
    statuses: list[int] = []

    def update(i: int):
        barrier.wait()
        statuses.append(_patch(client, write_headers, {"phone": f"tel-{i}"}).status_code)

    threads = [threading.Thread(target=update, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(statuses) == [200, 412, 412, 412, 412, 412]
    assert client.get("/customers/ALFKI").json()["version"] == 2


def test_update_is_visible_in_the_next_listing(client, write_headers, customer):
    assert client.get("/customers").json()["items"][0]["phone"] == "030"
    _patch(client, write_headers, {"phone": "nuevo"})
    assert client.get("/customers").json()["items"][0]["phone"] == "nuevo"


def test_update_with_a_non_ascii_look_alike_code_is_404(client, write_headers, customer):
    response = _patch(client, write_headers, {"phone": "x"}, code="alfk%C4%B1")
    assert response.status_code == 404
    assert client.get("/customers/ALFKI").json()["version"] == 1
