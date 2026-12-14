import os
from pathlib import Path
from urllib.parse import urlparse

import fakeredis
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.cache import ListCache
from app.config import Settings
from app.db import normalize_url
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
WRITE_KEY = "test-write-key"


def _to_psycopg_url(uri: str) -> str:
    return normalize_url(uri)


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    """PostgreSQL desechable: TEST_DATABASE_URL o, si no existe, uno embebido (pgserver)."""
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        name = urlparse(explicit).path.lstrip("/")
        if "test" not in name.lower():
            pytest.exit(
                "TEST_DATABASE_URL debe apuntar a una base de datos cuyo nombre contenga "
                "'test': los tests borran y recrean el esquema catalog.",
                returncode=2,
            )
        yield _to_psycopg_url(explicit)
        return
    try:
        import pgserver
    except ImportError:
        pytest.skip("Sin TEST_DATABASE_URL ni pgserver: se omiten los tests de integración")
    server = pgserver.get_server(tmp_path_factory.mktemp("pgdata"))
    try:
        yield _to_psycopg_url(server.get_uri())
    finally:
        server.cleanup()


@pytest.fixture(scope="session")
def migrated_database_url(database_url):
    engine = create_engine(database_url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS catalog CASCADE"))
        conn.execute(text("CREATE SCHEMA catalog"))
    engine.dispose()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    return database_url


@pytest.fixture
def db_engine(migrated_database_url):
    engine = create_engine(migrated_database_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE catalog.products, catalog.suppliers, catalog.categories "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine):
    with Session(db_engine, expire_on_commit=False) as session:
        yield session


@pytest.fixture
def settings(migrated_database_url) -> Settings:
    return Settings(
        database_url=migrated_database_url,
        redis_url="redis://localhost:6379/15",
        write_api_key=WRITE_KEY,
        cache_ttl_seconds=30,
    )


@pytest.fixture
def fake_redis():
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture
def cache(fake_redis) -> ListCache:
    return ListCache(fake_redis, ttl_seconds=30)


@pytest.fixture
def app(settings, cache, db_engine):
    return create_app(settings, cache)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def write_headers() -> dict[str, str]:
    return {"X-API-Key": WRITE_KEY}


@pytest.fixture
def make_category(db_session):
    from app.models import Category

    def _make(name: str = "Beverages", description: str | None = "Bebidas") -> Category:
        row = Category(category_name=name, description=description)
        db_session.add(row)
        db_session.commit()
        return row

    return _make


@pytest.fixture
def make_supplier(db_session):
    from app.models import Supplier

    def _make(company_name: str = "Exotic Liquids", **extra) -> Supplier:
        row = Supplier(company_name=company_name, **extra)
        db_session.add(row)
        db_session.commit()
        return row

    return _make


@pytest.fixture
def make_product(db_session, make_category, make_supplier):
    from app.models import Product

    def _make(name: str = "Chai", category=None, supplier=None, **extra) -> Product:
        category = category or make_category(f"Cat for {name}"[:15])
        supplier = supplier or make_supplier(f"Sup for {name}"[:40])
        row = Product(
            product_name=name,
            category_id=category.category_id,
            supplier_id=supplier.supplier_id,
            **extra,
        )
        db_session.add(row)
        db_session.commit()
        return row

    return _make
