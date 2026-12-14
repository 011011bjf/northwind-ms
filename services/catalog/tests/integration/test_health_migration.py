from sqlalchemy import inspect


def test_health_is_liveness(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_reports_database_and_cache(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "cache": "ok"}


def test_migration_created_three_tables_in_catalog_schema(db_engine):
    tables = set(inspect(db_engine).get_table_names(schema="catalog"))
    assert {"categories", "suppliers", "products", "alembic_version"} <= tables


def test_products_have_foreign_keys_and_indexes(db_engine):
    inspector = inspect(db_engine)
    fks = {fk["name"] for fk in inspector.get_foreign_keys("products", schema="catalog")}
    assert fks == {"fk_products_supplier_id", "fk_products_category_id"}
    indexes = {ix["name"] for ix in inspector.get_indexes("products", schema="catalog")}
    assert {"ix_products_category_id", "ix_products_supplier_id", "ix_products_discontinued"} <= indexes
