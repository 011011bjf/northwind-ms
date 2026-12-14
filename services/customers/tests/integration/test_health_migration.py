import pytest
from sqlalchemy import exc as sa_exc
from sqlalchemy import inspect, text


def test_health_is_liveness(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_reports_database_and_cache(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "cache": "ok"}


def test_migration_created_the_table_in_the_customers_schema(db_engine):
    tables = set(inspect(db_engine).get_table_names(schema="customers"))
    assert {"customers", "alembic_version"} <= tables


def test_indexes_exist(db_engine):
    indexes = {ix["name"] for ix in inspect(db_engine).get_indexes("customers", schema="customers")}
    assert {"ix_customers_lower_country", "ix_customers_lower_city"} <= indexes


@pytest.mark.parametrize("bad_id", ["ABCD", "ABCDEF", "alfki", "AB-DE", "AB DE", ""])
def test_database_rejects_a_malformed_customer_id(db_engine, bad_id):
    with pytest.raises((sa_exc.IntegrityError, sa_exc.DataError)), db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO customers.customers (customer_id, company_name) VALUES (:i, 'x')"),
            {"i": bad_id},
        )


def test_database_rejects_an_empty_company_name(db_engine):
    with pytest.raises(sa_exc.IntegrityError), db_engine.begin() as conn:
        conn.execute(text("INSERT INTO customers.customers (customer_id, company_name) VALUES ('ABCDE', '')"))
