import datetime as dt
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.crud import list_orders, get_order
from app.pricing import line_amount, order_total

D = dt.date


@pytest.fixture
def sample(make_order):
    make_order("VINET", D(1996, 7, 4), [(11, "14.00", 12, "0"), (42, "9.80", 10, "0"), (72, "34.80", 5, "0")],
               freight=Decimal("32.38"), ship_city="Reims", ship_country="France", shipped_date=D(1996, 7, 16))
    make_order("TOMSP", D(1996, 7, 5), [(51, "42.40", 40, "0.15"), (14, "18.60", 9, "0")])
    make_order("VINET", D(1996, 7, 8), [(41, "7.70", 10, "0")])
    make_order("HANAR", D(1996, 8, 1), [(65, "16.80", 15, "0.15"), (51, "42.40", 35, "0.05"), (41, "7.70", 1, "0.25")])


def ids(response):
    return [o["order_id"] for o in response.json()["items"]]


def test_list_is_paginated_and_ordered_by_number(client, sample):
    body = client.get("/orders").json()
    assert body["total"] == 4 and body["limit"] == 20 and body["offset"] == 0
    numbers = [o["order_id"] for o in body["items"]]
    assert numbers == sorted(numbers) and len(numbers) == 4
    first = body["items"][0]
    assert first["customer_id"] == "VINET" and first["line_count"] == 3
    assert first["total_amount"] == 168.00 + 98.00 + 174.00
    assert first["freight"] == 32.38 and first["shipped_date"] == "1996-07-16"
    assert set(first) == {
        "order_id", "customer_id", "order_date", "required_date", "shipped_date", "freight", "ship_name",
        "ship_address", "ship_city", "ship_region", "ship_postal_code", "ship_country", "line_count", "total_amount",
    }


def test_consecutive_pages_do_not_repeat_or_skip(client, sample):
    seen = []
    for offset in (0, 2):
        seen += ids(client.get("/orders", params={"limit": 2, "offset": offset}))
    assert seen == ids(client.get("/orders"))
    assert len(set(seen)) == 4


def test_page_out_of_range_is_empty(client, sample):
    body = client.get("/orders", params={"offset": 100}).json()
    assert body["items"] == [] and body["total"] == 4


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"limit": -1}, {"offset": -1}, {"limit": "x"}])
def test_invalid_pagination_is_422(client, params):
    response = client.get("/orders", params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_customer_filter_ignores_case(client, sample):
    assert len(ids(client.get("/orders", params={"customer_id": "vinet"}))) == 2
    assert client.get("/orders", params={"customer_id": "HANAR"}).json()["total"] == 1


@pytest.mark.parametrize("value", ["VIN", "VINETX", "VIN-T", "%%%%%", " VINET ", "", "VINßT", "vinetı"])
def test_malformed_customer_filter_is_422(client, sample, value):
    assert client.get("/orders", params={"customer_id": value}).status_code == 422


def test_date_range_includes_both_ends(client, sample):
    found = client.get("/orders", params={"date_from": "1996-07-05", "date_to": "1996-07-08"}).json()
    assert [o["order_date"] for o in found["items"]] == ["1996-07-05", "1996-07-08"]
    assert client.get("/orders", params={"date_from": "1996-07-08"}).json()["total"] == 2
    assert client.get("/orders", params={"date_to": "1996-07-04"}).json()["total"] == 1


def test_filters_combine(client, sample):
    found = client.get("/orders", params={"customer_id": "VINET", "date_from": "1996-07-05"}).json()
    assert found["total"] == 1 and found["items"][0]["order_date"] == "1996-07-08"


@pytest.mark.parametrize(
    "params", [{"date_from": "1996-07-09", "date_to": "1996-07-01"}, {"date_from": "ayer"}, {"date_to": "1996-13-40"}]
)
def test_invalid_dates_are_422(client, sample, params):
    assert client.get("/orders", params=params).status_code == 422


def test_filter_without_matches_is_an_empty_list(client, sample):
    response = client.get("/orders", params={"customer_id": "ZZZZZ"})
    assert response.status_code == 200
    assert response.json()["items"] == [] and response.json()["total"] == 0


def test_detail_has_header_sorted_lines_and_total(client, sample, db_session):
    number = ids(client.get("/orders"))[0]
    body = client.get(f"/orders/{number}").json()
    assert body["customer_id"] == "VINET" and body["ship_city"] == "Reims" and body["line_count"] == 3
    assert [ln["product_id"] for ln in body["lines"]] == [11, 42, 72]
    assert body["lines"][0] == {"product_id": 11, "unit_price": 14.0, "quantity": 12, "discount": 0.0, "line_amount": 168.0}
    assert body["total_amount"] == 440.0


def test_discount_is_applied_to_the_line_amount(client, sample):
    number = ids(client.get("/orders"))[1]
    lines = {ln["product_id"]: ln for ln in client.get(f"/orders/{number}").json()["lines"]}
    assert lines[51]["line_amount"] == 1441.60  # 42.40 x 40 x 0.85


def test_list_totals_match_the_detail_for_every_order(client, sample, db_session):
    for summary in client.get("/orders").json()["items"]:
        detail = client.get(f"/orders/{summary['order_id']}").json()
        assert summary["total_amount"] == detail["total_amount"]
        assert summary["line_count"] == detail["line_count"] == len(detail["lines"])


def test_sql_and_python_totals_agree_at_the_rounding_boundary(db_session, make_order):
    """El listado calcula en SQL y el detalle en Python: deben dar lo mismo en los límites del redondeo."""
    make_order(lines=[(1, "0.15", 1, "0.10"), (2, "0.05", 1, "0.10"), (3, "0.01", 1, "0.50"), (4, "33.33", 7, "0.07")])
    summaries, _ = list_orders(db_session, [], 20, 0)
    order = db_session.execute(text("SELECT max(order_id) FROM orders.orders")).scalar_one()
    detail = get_order(db_session, order)
    expected = order_total(line_amount(ln.unit_price, ln.quantity, ln.discount) for ln in detail.lines)
    assert summaries[0].total_amount == detail.total_amount == expected


def test_unknown_order_is_404(client, sample):
    for number in (99999, 2_147_483_647, 2_147_483_648, 99_999_999_999):
        response = client.get(f"/orders/{number}")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("value", ["abc", "0", "-5", "1.5"])
def test_invalid_order_number_is_422(client, value):
    assert client.get(f"/orders/{value}").status_code == 422


def test_second_listing_comes_from_the_cache(client, sample, fake_redis):
    client.get("/orders")
    keys = fake_redis.keys("orders:list:*")
    assert len(keys) == 1
    fake_redis.set(keys[0], '{"items": [], "total": 0, "limit": 20, "offset": 0}')
    assert client.get("/orders").json()["total"] == 0  # servido desde Redis


def test_reads_do_not_need_the_write_key_nor_other_services(client, sample, fake_services):
    fake_services.mode.update(customers="down", catalog="down")
    assert client.get("/orders").status_code == 200
    assert client.get(f"/orders/{ids(client.get('/orders'))[0]}").status_code == 200
    assert fake_services.calls == []
