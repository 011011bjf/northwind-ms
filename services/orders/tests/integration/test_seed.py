import os
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import Order, OrderLine
from app.seed import load_northwind, parse_northwind_sql

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind_sample.sql"


@pytest.fixture
def parsed():
    return parse_northwind_sql(SAMPLE.read_text(encoding="utf-8"))


def _counts(session):
    return (
        session.scalar(select(func.count()).select_from(Order)),
        session.scalar(select(func.count()).select_from(OrderLine)),
    )


def test_loads_orders_and_lines(db_session, parsed):
    assert load_northwind(db_session, parsed) == {"orders": 3, "order_lines": 8}
    assert _counts(db_session) == (3, 8)
    first = db_session.get(Order, 10248)
    assert first.customer_id == "VINET" and first.shipped_date is not None


def test_load_is_idempotent_and_does_not_overwrite(db_session, parsed):
    load_northwind(db_session, parsed)
    order = db_session.get(Order, 10248)
    order.ship_name = "cambiado"
    db_session.commit()
    assert load_northwind(db_session, parsed) == {"orders": 0, "order_lines": 0}
    db_session.expire_all()
    assert _counts(db_session) == (3, 8)
    assert db_session.get(Order, 10248).ship_name == "cambiado"


def test_sequence_continues_after_the_loaded_numbers(db_session, parsed):
    load_northwind(db_session, parsed)
    new = Order(customer_id="ALFKI", order_date=parsed["orders"][0]["order_date"])
    db_session.add(new)
    db_session.commit()
    assert new.order_id == 10251


def test_a_failure_leaves_nothing_loaded(db_session, parsed):
    broken = {"orders": parsed["orders"], "order_lines": parsed["order_lines"] + [
        {"order_id": 99999, "product_id": 1, "unit_price": 1, "quantity": 1, "discount": 0}
    ]}
    with pytest.raises(IntegrityError):
        load_northwind(db_session, broken)  # la última línea no tiene pedido: viola la clave foránea
    assert _counts(db_session) == (0, 0)


def test_empty_input_inserts_nothing(db_session):
    assert load_northwind(db_session, {"orders": [], "order_lines": []}) == {"orders": 0, "order_lines": 0}


def test_loading_does_not_call_other_services(db_session, parsed, fake_services):
    load_northwind(db_session, parsed)
    assert fake_services.calls == []


@pytest.mark.skipif(
    not os.environ.get("NORTHWIND_SQL_PATH") or not Path(os.environ.get("NORTHWIND_SQL_PATH", "")).exists(),
    reason="NORTHWIND_SQL_PATH no apunta al northwind.sql real",
)
def test_real_northwind_file_loads_830_orders_and_2155_lines(db_session):
    sql = Path(os.environ["NORTHWIND_SQL_PATH"]).read_text(encoding="utf-8")
    parsed = parse_northwind_sql(sql)
    load_northwind(db_session, parsed)
    assert _counts(db_session) == (830, 2155)
    assert load_northwind(db_session, parsed) == {"orders": 0, "order_lines": 0}
