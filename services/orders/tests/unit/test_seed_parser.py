import datetime as dt
from decimal import Decimal
from pathlib import Path

import pytest

from app.seed import parse_northwind_sql

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind_sample.sql"


@pytest.fixture(scope="module")
def parsed():
    return parse_northwind_sql(SAMPLE.read_text(encoding="utf-8"))


def test_only_orders_and_lines_are_extracted(parsed):
    assert set(parsed) == {"orders", "order_lines"}
    assert [o["order_id"] for o in parsed["orders"]] == [10248, 10249, 10250]
    assert len(parsed["order_lines"]) == 8


def test_employee_and_shipper_are_dropped_and_values_mapped(parsed):
    assert parsed["orders"][0] == {
        "order_id": 10248,
        "customer_id": "VINET",
        "order_date": dt.date(1996, 7, 4),
        "required_date": dt.date(1996, 8, 1),
        "shipped_date": dt.date(1996, 7, 16),
        "freight": Decimal("32.38"),
        "ship_name": "Vins et alcools Chevalier",
        "ship_address": "59 rue de l'Abbaye",
        "ship_city": "Reims",
        "ship_region": None,
        "ship_postal_code": "51100",
        "ship_country": "France",
    }


def test_null_dates_and_text_and_accents(parsed):
    third = parsed["orders"][2]
    assert third["shipped_date"] is None and third["ship_postal_code"] is None
    assert third["ship_region"] == "RJ"
    assert parsed["orders"][1]["ship_name"] == "Toms Spezialitäten"


def test_money_and_discount_are_rounded_to_two_decimals_half_up(parsed):
    line = parsed["order_lines"][1]
    assert line["unit_price"] == Decimal("9.80")
    assert parsed["order_lines"][4]["discount"] == Decimal("0.15")
    assert parsed["order_lines"][4]["unit_price"] == Decimal("42.40")
    assert parsed["order_lines"][0] == {
        "order_id": 10248, "product_id": 11, "unit_price": Decimal("14.00"), "quantity": 12, "discount": Decimal("0.00"),
    }


def test_other_tables_and_drop_are_ignored():
    sql = "DROP TABLE IF EXISTS orders;\nINSERT INTO shippers VALUES (1, 'x', 'y');\n"
    assert parse_northwind_sql(sql) == {"orders": [], "order_lines": []}


def test_unterminated_statement_is_an_error():
    with pytest.raises(ValueError):
        parse_northwind_sql("INSERT INTO orders VALUES (1, 'ALFKI'")


def test_wrong_column_count_is_an_error():
    with pytest.raises(ValueError, match="14 columnas"):
        parse_northwind_sql("INSERT INTO orders VALUES (1, 'ALFKI');")
    with pytest.raises(ValueError, match="5 columnas"):
        parse_northwind_sql("INSERT INTO order_details VALUES (1, 2);")


def test_missing_semicolon_is_an_error():
    with pytest.raises(ValueError, match="falta ';'"):
        parse_northwind_sql("INSERT INTO order_details VALUES (1, 2, 3, 4, 0)\n")


def test_unknown_token_and_unclosed_text():
    with pytest.raises(ValueError, match="no reconocido"):
        parse_northwind_sql("INSERT INTO order_details VALUES (@);")
    with pytest.raises(ValueError, match="sin cerrar"):
        parse_northwind_sql("INSERT INTO orders VALUES (1, 'abc")
