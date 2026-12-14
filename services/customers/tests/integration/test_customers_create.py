import threading

import pytest
from sqlalchemy import func, select

from app.models import Customer

VALID = {"customer_id": "ALFKI", "company_name": "Alfreds Futterkiste"}


def _count(db_session) -> int:
    db_session.expire_all()
    return db_session.scalar(select(func.count()).select_from(Customer))


def test_create_requires_the_write_key(client, db_session):
    assert client.post("/customers", json=VALID).status_code == 401
    assert client.post("/customers", json=VALID, headers={"X-API-Key": "mala"}).status_code == 401
    assert _count(db_session) == 0


def test_unauthorized_wins_even_over_a_malformed_body(client, write_headers, db_session):
    malformed = {"Content-Type": "application/json"}
    assert client.post("/customers", content="{no es json", headers=malformed).status_code == 401
    assert client.post("/customers", content="{no es json", headers={**malformed, **write_headers}).status_code == 422
    assert _count(db_session) == 0


def test_create_returns_201_with_etag_and_version_one(client, write_headers):
    response = client.post("/customers", json={**VALID, "city": "Berlin", "phone": "030"}, headers=write_headers)
    assert response.status_code == 201
    assert response.headers["ETag"] == '"1"'
    body = response.json()
    assert body["version"] == 1 and body["city"] == "Berlin" and body["region"] is None
    assert client.get("/customers/ALFKI").json() == body


def test_code_is_normalized_to_uppercase(client, write_headers):
    response = client.post("/customers", json={**VALID, "customer_id": " e2e01 "}, headers=write_headers)
    assert response.status_code == 201
    assert response.json()["customer_id"] == "E2E01"
    assert client.get("/customers/e2e01").status_code == 200


def test_duplicate_code_is_409_and_keeps_the_original(client, write_headers, db_session):
    client.post("/customers", json={**VALID, "phone": "original"}, headers=write_headers)
    for code in ("ALFKI", "alfki"):
        response = client.post(
            "/customers", json={"customer_id": code, "company_name": "Otro", "phone": "nuevo"}, headers=write_headers
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "conflict"
        assert response.json()["error"]["details"][0]["field"] == "customer_id"
    saved = client.get("/customers/ALFKI").json()
    assert saved["company_name"] == "Alfreds Futterkiste" and saved["phone"] == "original" and saved["version"] == 1
    assert _count(db_session) == 1


def test_simultaneous_creations_leave_exactly_one(client, write_headers, db_session):
    barrier = threading.Barrier(6)
    statuses: list[int] = []

    def create():
        barrier.wait()
        statuses.append(client.post("/customers", json=VALID, headers=write_headers).status_code)

    threads = [threading.Thread(target=create) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(statuses) == [201, 409, 409, 409, 409, 409]
    assert _count(db_session) == 1


@pytest.mark.parametrize(
    "payload,field",
    [
        ({"customer_id": "ABCD", "company_name": "x"}, "customer_id"),
        ({"customer_id": "ABCDEF", "company_name": "x"}, "customer_id"),
        ({"customer_id": "AB-DE", "company_name": "x"}, "customer_id"),
        ({"customer_id": "ÁBCDE", "company_name": "x"}, "customer_id"),
        ({"company_name": "x"}, "customer_id"),
        ({"customer_id": "ABCDE"}, "company_name"),
        ({"customer_id": "ABCDE", "company_name": ""}, "company_name"),
        ({"customer_id": "ABCDE", "company_name": "   "}, "company_name"),
        ({"customer_id": "ABCDE", "company_name": "x" * 41}, "company_name"),
        ({"customer_id": "ABCDE", "company_name": "x", "contact_name": "x" * 31}, "contact_name"),
        ({"customer_id": "ABCDE", "company_name": "x", "contact_title": "x" * 31}, "contact_title"),
        ({"customer_id": "ABCDE", "company_name": "x", "address": "x" * 61}, "address"),
        ({"customer_id": "ABCDE", "company_name": "x", "city": "x" * 16}, "city"),
        ({"customer_id": "ABCDE", "company_name": "x", "region": "x" * 16}, "region"),
        ({"customer_id": "ABCDE", "company_name": "x", "postal_code": "x" * 11}, "postal_code"),
        ({"customer_id": "ABCDE", "company_name": "x", "country": "x" * 16}, "country"),
        ({"customer_id": "ABCDE", "company_name": "x", "phone": "x" * 25}, "phone"),
        ({"customer_id": "ABCDE", "company_name": "x", "fax": "123"}, "fax"),
        ({"customer_id": "ABCDE", "company_name": "x", "version": 5}, "version"),
    ],
)
def test_invalid_data_is_422_with_the_offending_field(client, write_headers, db_session, payload, field):
    response = client.post("/customers", json=payload, headers=write_headers)
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    assert field in {d["field"] for d in body["details"]}
    assert _count(db_session) == 0


def test_every_error_is_reported_at_once(client, write_headers):
    response = client.post(
        "/customers", json={"customer_id": "X", "company_name": "", "city": "y" * 20}, headers=write_headers
    )
    assert {d["field"] for d in response.json()["error"]["details"]} >= {"customer_id", "company_name", "city"}


def test_blank_optional_fields_are_stored_as_null(client, write_headers):
    response = client.post(
        "/customers", json={**VALID, "contact_name": "   ", "region": "", "phone": " 555 "}, headers=write_headers
    )
    assert response.status_code == 201
    body = response.json()
    assert body["contact_name"] is None and body["region"] is None and body["phone"] == "555"


def test_text_is_trimmed(client, write_headers):
    response = client.post("/customers", json={**VALID, "company_name": "  Alfreds  "}, headers=write_headers)
    assert response.json()["company_name"] == "Alfreds"


def test_creation_is_visible_in_the_next_listing(client, write_headers):
    assert client.get("/customers").json()["total"] == 0
    client.post("/customers", json=VALID, headers=write_headers)
    assert client.get("/customers").json()["total"] == 1


@pytest.mark.parametrize("code", ["ABCß", "alfkı", "ＡＬＦＫＩ"])
def test_non_ascii_look_alike_codes_are_rejected_not_converted(client, write_headers, db_session, code):
    response = client.post("/customers", json={"customer_id": code, "company_name": "x"}, headers=write_headers)
    assert response.status_code == 422
    assert "customer_id" in {d["field"] for d in response.json()["error"]["details"]}
    assert _count(db_session) == 0
