import os
from pathlib import Path
from urllib.parse import urlparse

import fakeredis
import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.cache import ListCache
from app.clients import Upstreams
from app.config import Settings
from app.db import normalize_url
from app.main import create_app
from tests.fakes import FakeServices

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
                "'test': los tests borran y recrean el esquema orders.",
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
        conn.execute(text("DROP SCHEMA IF EXISTS orders CASCADE"))
        conn.execute(text("CREATE SCHEMA orders"))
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
        conn.execute(text("TRUNCATE orders.order_lines, orders.orders RESTART IDENTITY CASCADE"))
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
        customers_base_url="http://customers.test",
        catalog_base_url="http://catalog.test",
        upstream_timeout_seconds=2,
        cache_ttl_seconds=30,
    )


@pytest.fixture
def fake_redis():
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture
def cache(fake_redis) -> ListCache:
    return ListCache(fake_redis, ttl_seconds=30)


@pytest.fixture
def fake_services() -> FakeServices:
    return FakeServices()


@pytest.fixture
def upstreams(settings, fake_services) -> Upstreams:
    return Upstreams(
        settings.customers_base_url,
        settings.catalog_base_url,
        settings.upstream_timeout_seconds,
        transport=httpx.MockTransport(fake_services.handler),
    )


@pytest.fixture
def app(settings, cache, db_engine, upstreams):
    return create_app(settings, cache, upstreams)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def write_headers() -> dict[str, str]:
    return {"X-API-Key": WRITE_KEY}


@pytest.fixture
def make_order(db_session):
    """Inserta un pedido con sus líneas directamente en la base de datos de pruebas."""
    import datetime as dt
    from decimal import Decimal

    from app.models import Order, OrderLine

    def _make(
        customer_id: str = "ALFKI",
        order_date: dt.date = dt.date(1996, 7, 4),
        lines: list[tuple[int, str, int, str]] | None = None,
        **extra,
    ) -> Order:
        """`lines`: (product_id, unit_price, quantity, discount)."""
        lines = lines if lines is not None else [(1, "10.00", 2, "0")]
        order = Order(customer_id=customer_id, order_date=order_date, **extra)
        order.lines = [
            OrderLine(product_id=p, unit_price=Decimal(price), quantity=q, discount=Decimal(d))
            for p, price, q, d in lines
        ]
        db_session.add(order)
        db_session.commit()
        return order

    return _make
