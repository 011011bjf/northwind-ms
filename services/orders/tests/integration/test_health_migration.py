import datetime as dt

import pytest
from sqlalchemy import exc as sa_exc
from sqlalchemy import inspect, text

D = dt.date(2026, 1, 10)


def test_health_is_liveness(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_reports_database_and_cache(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "cache": "ok"}


def test_ready_does_not_depend_on_other_services(client, fake_services):
    fake_services.mode.update(customers="down", catalog="down")
    assert client.get("/health/ready").status_code == 200
    assert fake_services.calls == []


def test_migration_created_both_tables_in_the_orders_schema(db_engine):
    tables = set(inspect(db_engine).get_table_names(schema="orders"))
    assert {"orders", "order_lines", "alembic_version"} <= tables


def test_indexes_exist(db_engine):
    indexes = {ix["name"] for ix in inspect(db_engine).get_indexes("orders", schema="orders")}
    assert {"ix_orders_customer_id", "ix_orders_order_date"} <= indexes


def test_only_foreign_key_is_from_lines_to_their_order(db_engine):
    inspector = inspect(db_engine)
    assert inspector.get_foreign_keys("orders", schema="orders") == []
    fks = inspector.get_foreign_keys("order_lines", schema="orders")
    assert [(fk["referred_table"], fk["referred_schema"], fk["constrained_columns"]) for fk in fks] == [
        ("orders", "orders", ["order_id"])
    ]


def _insert_order(conn, **values):
    params = {"c": "ALFKI", "d": D, "r": None, "s": None, "f": 0, **values}
    return conn.execute(
        text(
            "INSERT INTO orders.orders (customer_id, order_date, required_date, shipped_date, freight) "
            "VALUES (:c, :d, :r, :s, :f) RETURNING order_id"
        ),
        params,
    ).scalar_one()


@pytest.mark.parametrize(
    "values",
    [
        {"c": "ABCD"}, {"c": "alfki"}, {"c": "AB-DE"},
        {"r": dt.date(2026, 1, 9)}, {"s": dt.date(2026, 1, 9)}, {"f": -1},
    ],
)
def test_database_rejects_invalid_order_headers(db_engine, values):
    with pytest.raises(sa_exc.IntegrityError), db_engine.begin() as conn:
        _insert_order(conn, **values)


def test_database_rejects_a_too_long_customer_id(db_engine):
    with pytest.raises((sa_exc.IntegrityError, sa_exc.DataError)), db_engine.begin() as conn:
        _insert_order(conn, c="ABCDEF")


def test_database_accepts_dates_on_the_order_date(db_engine):
    with db_engine.begin() as conn:
        _insert_order(conn, r=D, s=D)


@pytest.mark.parametrize(
    "line",
    [
        dict(p=0, u=1, q=1, d=0), dict(p=-1, u=1, q=1, d=0), dict(p=1, u=-1, q=1, d=0),
        dict(p=1, u=1, q=0, d=0), dict(p=1, u=1, q=1, d=1.5), dict(p=1, u=1, q=1, d=-0.1),
    ],
)
def test_database_rejects_invalid_lines(db_engine, line):
    with pytest.raises(sa_exc.IntegrityError), db_engine.begin() as conn:
        order_id = _insert_order(conn)
        conn.execute(
            text("INSERT INTO orders.order_lines VALUES (:o, :p, :u, :q, :d)"), {"o": order_id, **line}
        )


def test_database_rejects_a_repeated_product_in_the_same_order(db_engine):
    with pytest.raises(sa_exc.IntegrityError), db_engine.begin() as conn:
        order_id = _insert_order(conn)
        for _ in range(2):
            conn.execute(
                text("INSERT INTO orders.order_lines VALUES (:o, 1, 10, 1, 0)"), {"o": order_id}
            )


def test_database_rejects_a_line_without_order(db_engine):
    with pytest.raises(sa_exc.IntegrityError), db_engine.begin() as conn:
        conn.execute(text("INSERT INTO orders.order_lines VALUES (99999, 1, 10, 1, 0)"))
