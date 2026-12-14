import os
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import Customer
from app.seed import load_northwind, parse_northwind_sql

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "northwind_sample.sql"


@pytest.fixture
def parsed():
    return parse_northwind_sql(SAMPLE.read_text(encoding="utf-8"))


def _count(session):
    return session.scalar(select(func.count()).select_from(Customer))


def test_loads_all_rows(db_session, parsed):
    assert load_northwind(db_session, parsed) == {"customers": 4}
    assert _count(db_session) == 4
    alfki = db_session.get(Customer, "ALFKI")
    assert alfki.version == 1 and alfki.region is None and alfki.country == "Germany"


def test_load_is_idempotent_and_does_not_overwrite(db_session, parsed):
    load_northwind(db_session, parsed)
    alfki = db_session.get(Customer, "ALFKI")
    alfki.phone = "cambiado"
    alfki.version = 7
    db_session.commit()
    assert load_northwind(db_session, parsed) == {"customers": 0}
    db_session.expire_all()
    assert _count(db_session) == 4
    assert db_session.get(Customer, "ALFKI").phone == "cambiado"
    assert db_session.get(Customer, "ALFKI").version == 7


def test_empty_input_inserts_nothing(db_session):
    assert load_northwind(db_session, {"customers": []}) == {"customers": 0}


@pytest.mark.skipif(
    not os.environ.get("NORTHWIND_SQL_PATH") or not Path(os.environ.get("NORTHWIND_SQL_PATH", "")).exists(),
    reason="NORTHWIND_SQL_PATH no apunta al northwind.sql real",
)
def test_real_northwind_file_loads_91_customers(db_session):
    sql = Path(os.environ["NORTHWIND_SQL_PATH"]).read_text(encoding="utf-8")
    load_northwind(db_session, parse_northwind_sql(sql))
    assert _count(db_session) == 91
    assert load_northwind(db_session, parse_northwind_sql(sql)) == {"customers": 0}
