import datetime as dt
import threading
from unittest import mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models import Order, OrderLine
from app.schemas import today
from tests.fakes import product_body

LINES = [{"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 1, "discount": 0.1}]
VALID = {"customer_id": "alfki", "lines": LINES}


def counts(db_session):
    db_session.expire_all()
    return (
        db_session.scalar(select(func.count()).select_from(Order)),
        db_session.scalar(select(func.count()).select_from(OrderLine)),
    )


def post(client, headers, body=None, **extra):
    return client.post("/orders", json=body if body is not None else VALID, headers=headers, **extra)


def test_create_requires_the_write_key(client, db_session, fake_services):
    assert client.post("/orders", json=VALID).status_code == 401
    assert client.post("/orders", json=VALID, headers={"X-API-Key": "mala"}).status_code == 401
    assert counts(db_session) == (0, 0)
    assert fake_services.calls == []  # sin clave no se llama a nadie


def test_create_returns_201_with_location_prices_and_total(client, write_headers, make_order):
    make_order(lines=[(1, "1.00", 1, "0")])  # ya existe un pedido anterior
    response = post(client, write_headers)
    assert response.status_code == 201
    body = response.json()
    assert response.headers["Location"] == f"/orders/{body['order_id']}"
    assert body["customer_id"] == "ALFKI"
    assert body["order_date"] == today().isoformat() and body["shipped_date"] is None
    assert body["line_count"] == 2
    assert [(ln["product_id"], ln["unit_price"], ln["quantity"], ln["discount"], ln["line_amount"]) for ln in body["lines"]] == [
        (1, 18.0, 2, 0.0, 36.0), (2, 19.0, 1, 0.1, 17.1)
    ]
    assert body["total_amount"] == 53.1
    assert client.get(f"/orders/{body['order_id']}").json() == body


def test_new_numbers_follow_the_highest_existing_one(client, write_headers, make_order):
    existing = make_order().order_id
    assert post(client, write_headers).json()["order_id"] > existing


def test_optional_fields_are_stored(client, write_headers):
    body = {**VALID, "required_date": (today() + dt.timedelta(days=10)).isoformat(), "freight": 12.5,
            "ship_name": " Alfreds ", "ship_city": "Berlin", "ship_country": "Germany"}
    created = post(client, write_headers, body).json()
    assert created["freight"] == 12.5 and created["ship_name"] == "Alfreds"
    assert created["required_date"] == body["required_date"] and created["ship_region"] is None


def test_blank_destination_is_stored_as_null(client, write_headers):
    created = post(client, write_headers, {**VALID, "ship_name": "   ", "ship_city": "", "ship_address": " x "}).json()
    assert created["ship_name"] is None and created["ship_city"] is None and created["ship_address"] == "x"


def test_required_date_of_today_is_accepted(client, write_headers):
    assert post(client, write_headers, {**VALID, "required_date": today().isoformat()}).status_code == 201


def test_unknown_customer_is_422_and_nothing_is_saved(client, write_headers, db_session):
    response = post(client, write_headers, {**VALID, "customer_id": "ZZZZZ"})
    assert response.status_code == 422
    assert [d["field"] for d in response.json()["error"]["details"]] == ["customer_id"]
    assert counts(db_session) == (0, 0)


def test_unknown_and_discontinued_products_are_reported_per_line(client, write_headers, db_session):
    lines = [{"product_id": 1, "quantity": 1}, {"product_id": 999, "quantity": 1}, {"product_id": 5, "quantity": 1}]
    response = post(client, write_headers, {"customer_id": "ALFKI", "lines": lines})
    assert response.status_code == 422
    details = {d["field"]: d["message"] for d in response.json()["error"]["details"]}
    assert set(details) == {"lines.1.product_id", "lines.2.product_id"}
    assert "no existe" in details["lines.1.product_id"] and "descontinuado" in details["lines.2.product_id"]
    assert counts(db_session) == (0, 0)  # ni el pedido ni las líneas válidas


def test_customer_and_product_errors_are_reported_together(client, write_headers):
    response = post(client, write_headers, {"customer_id": "ZZZZZ", "lines": [{"product_id": 999, "quantity": 1}]})
    assert {d["field"] for d in response.json()["error"]["details"]} == {"customer_id", "lines.0.product_id"}


@pytest.mark.parametrize(
    "body,field",
    [
        ({"customer_id": "alfki", "lines": []}, "lines"),
        ({"customer_id": "alfki"}, "lines"),
        ({"lines": LINES}, "customer_id"),
        ({"customer_id": "ABCß", "lines": LINES}, "customer_id"),
        ({"customer_id": "alfkı", "lines": LINES}, "customer_id"),
        ({"customer_id": "AB", "lines": LINES}, "customer_id"),
        ({"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": 0}]}, "lines.0.quantity"),
        ({"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": -3}]}, "lines.0.quantity"),
        ({"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": 32768}]}, "lines.0.quantity"),
        ({"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": 1.5}]}, "lines.0.quantity"),
        ({"customer_id": "alfki", "lines": [{"product_id": 0, "quantity": 1}]}, "lines.0.product_id"),
        ({"customer_id": "alfki", "lines": [{"product_id": 32768, "quantity": 1}]}, "lines.0.product_id"),
        ({"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": 1, "discount": 1.5}]}, "lines.0.discount"),
        ({"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": 1, "discount": -0.1}]}, "lines.0.discount"),
        ({"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": 1, "discount": 0.155}]}, "lines.0.discount"),
        ({"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": 1}, {"product_id": 1, "quantity": 2}]}, "lines"),
        ({"customer_id": "alfki", "lines": [{"product_id": 1, "quantity": 1, "unit_price": 0.01}]}, "lines.0.unit_price"),
        ({**VALID, "shipped_date": "2026-01-01"}, "shipped_date"),
        ({**VALID, "order_date": "2026-01-01"}, "order_date"),
        ({**VALID, "required_date": (today() - dt.timedelta(days=1)).isoformat()}, "required_date"),
        ({**VALID, "required_date": "mañana"}, "required_date"),
        ({**VALID, "freight": -1}, "freight"),
        ({**VALID, "freight": 1.005}, "freight"),
        ({**VALID, "freight": 100000000}, "freight"),
        ({**VALID, "ship_name": "x" * 41}, "ship_name"),
        ({**VALID, "ship_address": "x" * 61}, "ship_address"),
        ({**VALID, "ship_city": "x" * 16}, "ship_city"),
        ({**VALID, "ship_region": "x" * 16}, "ship_region"),
        ({**VALID, "ship_postal_code": "x" * 11}, "ship_postal_code"),
        ({**VALID, "ship_country": "x" * 16}, "ship_country"),
        ({**VALID, "employee_id": 3}, "employee_id"),
    ],
)
def test_invalid_data_is_422_without_calling_other_services(client, write_headers, db_session, fake_services, body, field):
    response = post(client, write_headers, body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error" and field in {d["field"] for d in error["details"]}
    assert counts(db_session) == (0, 0)
    assert fake_services.calls == []


def test_more_than_100_lines_is_422(client, write_headers, fake_services):
    ids = fake_services.add_products(101)
    body = {"customer_id": "ALFKI", "lines": [{"product_id": i, "quantity": 1} for i in ids]}
    assert post(client, write_headers, body).status_code == 422
    assert fake_services.calls == []


def test_exactly_100_lines_is_accepted(client, write_headers, fake_services):
    ids = fake_services.add_products(100)
    body = {"customer_id": "ALFKI", "lines": [{"product_id": i, "quantity": 1} for i in ids]}
    response = post(client, write_headers, body)
    assert response.status_code == 201 and response.json()["line_count"] == 100
    assert response.json()["total_amount"] == 500.0


def test_malformed_json_without_key_is_401_and_with_key_is_422(client, write_headers):
    assert client.post("/orders", content=b"{no json", headers={"Content-Type": "application/json"}).status_code == 401
    assert client.post("/orders", content=b"{no json", headers={**write_headers, "Content-Type": "application/json"}).status_code == 422


def test_all_errors_are_reported_at_once(client, write_headers):
    body = {"customer_id": "x", "lines": [{"product_id": 0, "quantity": 0}], "freight": -1}
    fields = {d["field"] for d in post(client, write_headers, body).json()["error"]["details"]}
    assert {"customer_id", "lines.0.product_id", "lines.0.quantity", "freight"} <= fields


def test_price_is_a_snapshot(client, write_headers, fake_services):
    created = post(client, write_headers).json()
    fake_services.products[1] = product_body(1, 99.0)
    fake_services.customers.clear()
    again = client.get(f"/orders/{created['order_id']}").json()
    assert again["lines"][0]["unit_price"] == 18.0 and again["total_amount"] == created["total_amount"]


def test_two_identical_requests_create_two_orders(client, write_headers, db_session):
    first, second = post(client, write_headers).json(), post(client, write_headers).json()
    assert first["order_id"] != second["order_id"]
    assert counts(db_session) == (2, 4)


def test_concurrent_creations_get_distinct_numbers(client, write_headers):
    barrier = threading.Barrier(5)
    results: list[int] = []

    def create():
        barrier.wait()
        results.append(post(client, write_headers).json()["order_id"])

    threads = [threading.Thread(target=create) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(results)) == 5  # la secuencia puede dejar huecos, pero nunca repite


def test_a_database_failure_midway_leaves_neither_order_nor_lines(app, write_headers, db_session):
    original = OrderLine.__init__

    def explode(self, *args, **kwargs):
        original(self, *args, **kwargs)
        if kwargs.get("product_id") == 2:
            raise RuntimeError("fallo a mitad de la creación")

    with TestClient(app, raise_server_exceptions=False) as quiet:
        with mock.patch.object(OrderLine, "__init__", explode):
            failing = quiet.post("/orders", json=VALID, headers=write_headers)
        assert failing.status_code == 500
        assert counts(db_session) == (0, 0)
        assert post(quiet, write_headers).status_code == 201  # el servicio sigue vivo


def test_a_commit_failure_rolls_everything_back(app, write_headers, db_session):
    from sqlalchemy.orm import Session

    def failing_commit(self):
        original_flush = self.flush
        original_flush()
        self.rollback()
        raise RuntimeError("commit fallido")

    with TestClient(app, raise_server_exceptions=False) as quiet, mock.patch.object(Session, "commit", failing_commit):
        response = quiet.post("/orders", json=VALID, headers=write_headers)
    assert response.status_code == 500 and "commit fallido" not in response.text
    assert counts(db_session) == (0, 0)


def test_creation_is_visible_in_the_next_listing(client, write_headers):
    assert client.get("/orders").json()["total"] == 0
    post(client, write_headers)
    assert client.get("/orders").json()["total"] == 1


def test_creation_with_other_services_down_is_503_and_priority_over_422(client, write_headers, db_session, fake_services):
    fake_services.mode["catalog"] = "down"
    for body in (VALID, {**VALID, "customer_id": "ZZZZZ"}):  # incluso con cliente inexistente
        response = post(client, write_headers, body)
        assert response.status_code == 503 and response.json()["error"]["code"] == "dependency_unavailable"
    assert counts(db_session) == (0, 0)
