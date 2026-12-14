"""Qué pasa cuando se pierde PostgreSQL o Redis: mensaje claro y el proceso sigue vivo."""

import socket
import threading
import time

import httpx
import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc

from app.cache import ListCache, build_redis_client
from app.clients import Upstreams
from app.config import Settings
from app.db import build_engine, build_session_factory, get_session
from app.main import create_app
from tests.fakes import FakeServices

SECRET_PASSWORD = "super-secret-pw"
HEADERS = {"X-API-Key": "k"}
ORDER = {"customer_id": "ALFKI", "lines": [{"product_id": 1, "quantity": 1}]}


def _upstreams(fake: FakeServices | None = None, timeout: float = 2.0) -> Upstreams:
    fake = fake or FakeServices()
    return Upstreams(
        "http://customers.test", "http://catalog.test", timeout, transport=httpx.MockTransport(fake.handler)
    )


def _settings(db_url: str | None = None, **extra) -> Settings:
    return Settings(
        database_url=db_url or f"postgresql+psycopg://orders_svc:{SECRET_PASSWORD}@127.0.0.1:1/northwind",
        redis_url="redis://127.0.0.1:1/0",
        write_api_key="k",
        customers_base_url="http://customers.test",
        catalog_base_url="http://catalog.test",
        db_connect_timeout_seconds=1,
        **extra,
    )


class _Down:
    """Cliente de Redis que falla siempre, como un servidor caído."""

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise redis.ConnectionError(f"redis://:{SECRET_PASSWORD}@127.0.0.1 caído")

        return fail


def _assert_clean_503(response):
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"
    body = response.text
    assert response.json()["error"]["code"] == "database_unavailable"
    for leak in (SECRET_PASSWORD, "127.0.0.1", "Traceback", "psycopg", "OperationalError"):
        assert leak not in body


# ---------- PostgreSQL ----------


@pytest.fixture
def db_down_client():
    app = create_app(_settings(), ListCache(None, 30), _upstreams())
    with TestClient(app) as client:
        yield client


def test_db_unreachable_gives_503_on_reads_and_writes(db_down_client):
    _assert_clean_503(db_down_client.get("/orders"))
    _assert_clean_503(db_down_client.get("/orders/10248"))
    _assert_clean_503(db_down_client.post("/orders", json=ORDER, headers=HEADERS))


def test_503_arrives_within_five_seconds(db_down_client):
    """SC-006: con el timeout de conexión configurado, el 503 no se hace esperar."""
    for call in (
        lambda: db_down_client.get("/orders"),
        lambda: db_down_client.post("/orders", json=ORDER, headers=HEADERS),
    ):
        started = time.monotonic()
        _assert_clean_503(call())
        assert time.monotonic() - started < 5


def test_process_stays_alive_after_database_failures(db_down_client):
    for _ in range(3):
        _assert_clean_503(db_down_client.get("/orders"))
    assert db_down_client.get("/health").status_code == 200


def test_liveness_ok_but_readiness_503_when_db_is_down(db_down_client):
    assert db_down_client.get("/health").json() == {"status": "ok"}
    _assert_clean_503(db_down_client.get("/health/ready"))


def test_error_in_the_middle_of_a_request_is_also_503(settings, db_engine):
    """Conexión perdida durante la consulta (no solo al conectar)."""
    app = create_app(settings, ListCache(None, 30), _upstreams())

    def broken_session():
        raise sa_exc.OperationalError("SELECT 1", {}, Exception("server closed the connection unexpectedly"))
        yield  # pragma: no cover

    app.dependency_overrides[get_session] = broken_session
    with TestClient(app) as client:
        _assert_clean_503(client.get("/orders"))


def test_database_recovers_without_restarting_the_service(settings, db_engine, make_order):
    app = create_app(settings, ListCache(None, 30), _upstreams())
    make_order("ALFKI")
    with TestClient(app) as client:
        original = app.dependency_overrides.copy()

        def broken_session():
            raise sa_exc.OperationalError("SELECT 1", {}, Exception("down"))
            yield  # pragma: no cover

        app.dependency_overrides[get_session] = broken_session
        _assert_clean_503(client.get("/orders"))
        app.dependency_overrides = original  # vuelve la base de datos
        assert client.get("/orders").status_code == 200
        assert client.get("/health/ready").json()["database"] == "ok"


# ---------- Redis ----------


def test_redis_down_reads_still_work(settings, db_engine, make_order):
    make_order("ALFKI")
    app = create_app(settings, ListCache(_Down(), 30), _upstreams())
    with TestClient(app) as client:
        started = time.monotonic()
        response = client.get("/orders")
        assert response.status_code == 200
        assert response.json()["total"] == 1
        assert time.monotonic() - started < 2


def test_redis_down_writes_still_succeed(settings, db_engine, caplog):
    app = create_app(settings, ListCache(_Down(), 30), _upstreams())
    with TestClient(app) as client, caplog.at_level("WARNING"):
        created = client.post("/orders", json=ORDER, headers={"X-API-Key": "test-write-key"})
        assert created.status_code == 201
    assert SECRET_PASSWORD not in caplog.text
    assert "No se pudo invalidar la caché" in caplog.text


def test_readiness_reports_degraded_cache_without_failing(settings, db_engine):
    app = create_app(settings, ListCache(_Down(), 30), _upstreams())
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "cache": "degraded"}


@pytest.fixture
def silent_redis_port():
    """Un 'Redis' que acepta conexiones pero nunca responde (servidor colgado)."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(5)
    held: list[socket.socket] = []
    stop = threading.Event()

    def accept_forever():
        server.settimeout(0.2)
        while not stop.is_set():
            try:
                held.append(server.accept()[0])
            except OSError:
                continue

    thread = threading.Thread(target=accept_forever, daemon=True)
    thread.start()
    yield server.getsockname()[1]
    stop.set()
    thread.join(timeout=1)
    for conn in held:
        conn.close()
    server.close()


def test_slow_redis_hits_the_timeout_and_listing_still_answers(settings, db_engine, make_order, silent_redis_port):
    make_order("ALFKI")
    client_redis = build_redis_client(f"redis://127.0.0.1:{silent_redis_port}/0", timeout_seconds=0.3)
    app = create_app(settings, ListCache(client_redis, 30), _upstreams())
    with TestClient(app) as client:
        started = time.monotonic()
        response = client.get("/orders")
        elapsed = time.monotonic() - started
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert elapsed < 2, f"la lectura tardó {elapsed:.2f}s con Redis colgado"


def test_redis_timeout_is_taken_from_settings(settings):
    app = create_app(
        Settings(
            database_url=settings.database_url,
            redis_url="redis://127.0.0.1:1/0",
            write_api_key="k",
            customers_base_url="http://customers.test",
            catalog_base_url="http://catalog.test",
            redis_timeout_seconds=0.25,
        )
    )
    pool_kwargs = app.state.cache._client.connection_pool.connection_kwargs
    assert pool_kwargs["socket_timeout"] == 0.25
    assert pool_kwargs["socket_connect_timeout"] == 0.25


# ---------- Errores inesperados ----------


def test_unexpected_error_is_generic_500_with_reference_and_log(settings, db_engine, caplog):
    app = create_app(settings, ListCache(None, 30), _upstreams())

    @app.get("/boom")
    def boom():
        raise RuntimeError("detalle interno confidencial")

    with TestClient(app, raise_server_exceptions=False) as client, caplog.at_level("ERROR"):
        response = client.get("/boom")
        after = client.get("/health")
    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "internal_error"
    assert "confidencial" not in response.text and "Traceback" not in response.text
    reference = error["message"].split("Referencia para soporte: ")[1].rstrip(".")
    assert reference in caplog.text  # el identificador permite encontrar la traza en el log
    assert after.status_code == 200  # el proceso sigue vivo


def test_unknown_route_uses_the_error_envelope(client):
    response = client.get("/no-existe")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_any_database_range_error_is_422_not_500(settings, db_engine):
    """Defensa en profundidad: un DataError que se escape de la validación no debe ser un 500."""
    app = create_app(settings, ListCache(None, 30), _upstreams())

    def failing_session():
        raise sa_exc.DataError("SELECT", {}, Exception("smallint out of range"))
        yield  # pragma: no cover

    app.dependency_overrides[get_session] = failing_session
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/orders")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "smallint" not in response.text


# ---------- customers y catalog ----------


@pytest.fixture
def upstream_app(settings, db_engine):
    fake = FakeServices()
    app = create_app(settings, ListCache(None, 30), _upstreams(fake, timeout=1.0))
    app.state.fake = fake
    return app


def _assert_dependency_503(response, service_word):
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"
    assert response.json()["error"]["code"] == "dependency_unavailable"
    assert service_word in response.json()["error"]["message"]
    for leak in ("customers.test", "catalog.test", "http://", "Traceback", "ConnectError"):
        assert leak not in response.text


def _count_orders(db_session) -> int:
    from sqlalchemy import func, select

    from app.models import Order

    db_session.expire_all()
    return db_session.scalar(select(func.count()).select_from(Order))


@pytest.mark.parametrize("service,word", [("customers", "clientes"), ("catalog", "catálogo")])
@pytest.mark.parametrize("mode", ["down", "error500", "badjson", "nofields", "slow"])
def test_creation_with_a_failing_service_is_503_within_5_seconds_and_saves_nothing(
    upstream_app, write_headers, db_session, service, word, mode
):
    upstream_app.state.fake.mode[service] = mode
    upstream_app.state.fake.slow_seconds = 3.0
    with TestClient(upstream_app) as client:
        started = time.monotonic()
        response = client.post("/orders", json=ORDER, headers=write_headers)
        elapsed = time.monotonic() - started
    _assert_dependency_503(response, word)
    assert elapsed < 5, f"la respuesta tardó {elapsed:.2f}s"
    assert _count_orders(db_session) == 0


def test_a_slow_catalog_with_100_distinct_products_still_answers_503_within_5_seconds(
    upstream_app, write_headers, db_session
):
    fake = upstream_app.state.fake
    ids = fake.add_products(100)
    fake.mode["catalog"] = "slow"
    fake.slow_seconds = 3.0
    body = {"customer_id": "ALFKI", "lines": [{"product_id": i, "quantity": 1} for i in ids]}
    with TestClient(upstream_app) as client:
        started = time.monotonic()
        response = client.post("/orders", json=body, headers=write_headers)
        elapsed = time.monotonic() - started
    _assert_dependency_503(response, "catálogo")
    assert elapsed < 5, f"con 100 productos y un catálogo lento tardó {elapsed:.2f}s"
    assert _count_orders(db_session) == 0


def test_reads_keep_working_while_both_services_are_down(upstream_app, make_order):
    number = make_order().order_id
    upstream_app.state.fake.mode.update(customers="down", catalog="down")
    with TestClient(upstream_app) as client:
        assert client.get("/orders").status_code == 200
        assert client.get(f"/orders/{number}").status_code == 200
        assert client.get("/health/ready").json()["database"] == "ok"
    assert upstream_app.state.fake.calls == []


def test_services_recover_without_restarting(upstream_app, write_headers):
    fake = upstream_app.state.fake
    with TestClient(upstream_app) as client:
        fake.mode["catalog"] = "down"
        assert client.post("/orders", json=ORDER, headers=write_headers).status_code == 503
        fake.mode["catalog"] = "ok"
        assert client.post("/orders", json=ORDER, headers=write_headers).status_code == 201


# ---------- Pool de conexiones agotado ----------


def test_a_saturated_pool_answers_503_within_the_connect_timeout(settings, db_engine):
    """Con todas las conexiones ocupadas, esperar una libre no puede durar los 30 s por defecto."""
    app = create_app(settings, ListCache(None, 30), _upstreams())
    small = build_engine(settings.database_url, 1, pool_size=1, max_overflow=0)
    app.state.engine = small
    app.state.session_factory = build_session_factory(small)
    held = small.connect()  # ocupa la única conexión del pool
    try:
        with TestClient(app) as client:
            started = time.monotonic()
            reads = client.get("/orders")
            ready = client.get("/health/ready")
            elapsed = time.monotonic() - started
        _assert_clean_503(reads)
        assert ready.status_code == 503
        assert elapsed < 5, f"con el pool agotado tardó {elapsed:.2f}s"
    finally:
        held.close()


def test_the_pool_recovers_when_a_connection_is_released(settings, db_engine):
    app = create_app(settings, ListCache(None, 30), _upstreams())
    small = build_engine(settings.database_url, 1, pool_size=1, max_overflow=0)
    app.state.engine = small
    app.state.session_factory = build_session_factory(small)
    held = small.connect()
    with TestClient(app) as client:
        _assert_clean_503(client.get("/orders"))
        held.close()
        assert client.get("/orders").status_code == 200
