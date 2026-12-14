import os
from pathlib import Path

import pytest
from sqlalchemy import func, select, text

from app.models import Category, Product, Supplier
from app.seed import load_northwind, parse_northwind_sql

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind_sample.sql"


@pytest.fixture
def parsed():
    return parse_northwind_sql(SAMPLE.read_text(encoding="utf-8"))


def _counts(session):
    return tuple(
        session.scalar(select(func.count()).select_from(model))
        for model in (Category, Supplier, Product)
    )


def test_loads_all_rows_and_foreign_keys_are_valid(db_session, parsed):
    inserted = load_northwind(db_session, parsed)
    assert inserted == {"categories": 3, "suppliers": 3, "products": 6}
    assert _counts(db_session) == (3, 3, 6)
    orphans = db_session.scalar(
        text(
            "SELECT count(*) FROM catalog.products p "
            "LEFT JOIN catalog.categories c USING (category_id) "
            "LEFT JOIN catalog.suppliers s USING (supplier_id) "
            "WHERE c.category_id IS NULL OR s.supplier_id IS NULL"
        )
    )
    assert orphans == 0


def test_load_is_idempotent(db_session, parsed):
    load_northwind(db_session, parsed)
    second = load_northwind(db_session, parsed)
    assert second == {"categories": 0, "suppliers": 0, "products": 0}
    assert _counts(db_session) == (3, 3, 6)


def test_sequences_continue_after_loaded_ids(db_session, parsed):
    load_northwind(db_session, parsed)
    new = Category(category_name="Nueva")
    db_session.add(new)
    db_session.commit()
    assert new.category_id == 4


def test_loaded_values_are_converted(db_session, parsed):
    load_northwind(db_session, parsed)
    gumbo = db_session.get(Product, 5)
    assert str(gumbo.unit_price) == "21.35"
    assert gumbo.discontinued is True
    assert gumbo.version == 1


@pytest.mark.skipif(
    not os.environ.get("NORTHWIND_SQL_PATH") or not Path(os.environ.get("NORTHWIND_SQL_PATH", "")).exists(),
    reason="NORTHWIND_SQL_PATH no apunta al northwind.sql real",
)
def test_real_northwind_file_loads_expected_counts(db_session):
    text_sql = Path(os.environ["NORTHWIND_SQL_PATH"]).read_text(encoding="utf-8")
    load_northwind(db_session, parse_northwind_sql(text_sql))
    assert _counts(db_session) == (8, 29, 77)
