from decimal import Decimal
from pathlib import Path

import pytest

from app.seed import parse_northwind_sql

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind_sample.sql"


@pytest.fixture(scope="module")
def parsed():
    return parse_northwind_sql(SAMPLE.read_text(encoding="utf-8"))


def test_only_catalog_tables_are_extracted(parsed):
    assert set(parsed) == {"categories", "suppliers", "products"}
    assert (len(parsed["categories"]), len(parsed["suppliers"]), len(parsed["products"])) == (3, 3, 6)


def test_picture_column_is_dropped(parsed):
    assert parsed["categories"][0] == {
        "category_id": 1,
        "category_name": "Beverages",
        "description": "Soft drinks, coffees, teas, beers, and ales",
        "version": 1,
    }


def test_multiline_text_is_preserved(parsed):
    assert parsed["categories"][2]["description"] == "Seaweed and\nfish"


def test_escaped_quotes_and_null(parsed):
    supplier = parsed["suppliers"][2]
    assert supplier["company_name"] == "Grandma Kelly's Homestead"
    first = parsed["suppliers"][0]
    assert first["region"] is None
    assert set(first) == {
        "supplier_id", "company_name", "contact_name", "contact_title", "address",
        "city", "region", "postal_code", "country", "phone", "version",
    }  # fax y homepage descartados


def test_supplier_comes_before_category_in_source_order(parsed):
    product = parsed["products"][2]  # (3, 'Aniseed Syrup', supplier 1, category 2, ...)
    assert (product["supplier_id"], product["category_id"]) == (1, 2)


def test_unit_price_is_rounded_to_two_decimals(parsed):
    by_id = {p["product_id"]: p for p in parsed["products"]}
    assert by_id[5]["unit_price"] == Decimal("21.35")
    assert by_id[6]["unit_price"] == Decimal("9.80")
    assert by_id[1]["unit_price"] == Decimal("18.00")


def test_discontinued_is_boolean(parsed):
    by_id = {p["product_id"]: p for p in parsed["products"]}
    assert by_id[1]["discontinued"] is True
    assert by_id[2]["discontinued"] is False


def test_null_optional_text_in_products(parsed):
    assert {p["product_id"]: p for p in parsed["products"]}[6]["quantity_per_unit"] is None


def test_wrong_column_count_is_reported():
    with pytest.raises(ValueError, match="categories"):
        parse_northwind_sql("INSERT INTO categories VALUES (1, 'x');")


def test_unterminated_statement_is_reported():
    with pytest.raises(ValueError):
        parse_northwind_sql("INSERT INTO categories VALUES (1, 'x', 'y', '\\x'")


def test_product_without_category_is_rejected():
    sql = "INSERT INTO products VALUES (1, 'A', 1, NULL, NULL, 1, 1, 1, 1, 0);"
    with pytest.raises(ValueError, match="category_id"):
        parse_northwind_sql(sql)
