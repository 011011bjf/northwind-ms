from pathlib import Path

import pytest

from app.seed import parse_northwind_sql

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind_sample.sql"


@pytest.fixture(scope="module")
def parsed():
    return parse_northwind_sql(SAMPLE.read_text(encoding="utf-8"))


def test_only_customers_are_extracted(parsed):
    assert set(parsed) == {"customers"}
    assert [r["customer_id"] for r in parsed["customers"]] == ["ALFKI", "ANATR", "BONAP", "CENTC"]


def test_fax_is_dropped_and_values_are_mapped(parsed):
    assert parsed["customers"][0] == {
        "customer_id": "ALFKI",
        "company_name": "Alfreds Futterkiste",
        "contact_name": "Maria Anders",
        "contact_title": "Sales Representative",
        "address": "Obere Str. 57",
        "city": "Berlin",
        "region": None,
        "postal_code": "12209",
        "country": "Germany",
        "phone": "030-0074321",
        "version": 1,
    }
    assert all("fax" not in row for row in parsed["customers"])


def test_escaped_quotes_accents_and_null(parsed):
    assert parsed["customers"][2]["company_name"] == "Bon app'"
    assert parsed["customers"][1]["address"] == "Avda. de la Constitución 2222"
    assert parsed["customers"][3]["phone"] == "(5) 555-3392"


def test_drop_table_and_other_tables_are_ignored():
    sql = "DROP TABLE IF EXISTS customers;\nINSERT INTO categories VALUES (1, 'x', 'y', '');\n"
    assert parse_northwind_sql(sql) == {"customers": []}


def test_unterminated_statement_is_an_error():
    with pytest.raises(ValueError):
        parse_northwind_sql("INSERT INTO customers VALUES ('ALFKI', 'x'")


def test_wrong_column_count_is_an_error():
    with pytest.raises(ValueError, match="11 columnas"):
        parse_northwind_sql("INSERT INTO customers VALUES ('ALFKI', 'x');")


def test_missing_semicolon_is_an_error():
    row = "'ALFKI', 'x', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL"
    with pytest.raises(ValueError, match="falta ';'"):
        parse_northwind_sql(f"INSERT INTO customers VALUES ({row})\n")


def test_numbers_and_unknown_tokens():
    row = "'ALFKI', 'x', 1.5, 2, NULL, NULL, NULL, NULL, NULL, NULL, NULL"
    assert parse_northwind_sql(f"INSERT INTO customers VALUES ({row});")["customers"][0]["contact_name"] == 1.5
    with pytest.raises(ValueError, match="no reconocido"):
        parse_northwind_sql("INSERT INTO customers VALUES (@);")
    with pytest.raises(ValueError, match="sin cerrar"):
        parse_northwind_sql("INSERT INTO customers VALUES ('abc")
