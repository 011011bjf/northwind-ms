"""Fixtures comunes: configuración ficticia y un `web` cuyas llamadas a los servicios son simuladas."""

import httpx
import pytest
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient

KEYS = {
    "catalog": "clave-catalog-de-prueba",
    "customers": "clave-customers-de-prueba",
    "orders": "clave-orders-de-prueba",
}
BASE = {
    "catalog": "http://catalog.interno:8000",
    "customers": "http://customers.interno:8001",
    "orders": "http://orders.interno:8002",
}


def valid_values() -> dict:
    return {
        "catalog_base_url": BASE["catalog"],
        "customers_base_url": BASE["customers"],
        "orders_base_url": BASE["orders"],
        "catalog_write_api_key": KEYS["catalog"],
        "customers_write_api_key": KEYS["customers"],
        "orders_write_api_key": KEYS["orders"],
        "upstream_timeout_seconds": 1,
    }


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, **{**valid_values(), **overrides})


class Upstream:
    """Servicios simulados: registra las peticiones y responde con lo que cada prueba defina."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.handler = lambda request: httpx.Response(200, json={"ok": True})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request)


@pytest.fixture
def upstream() -> Upstream:
    return Upstream()


@pytest.fixture
def client(upstream: Upstream):
    app = create_app(make_settings(), transport=httpx.MockTransport(upstream))
    with TestClient(app) as test_client:
        yield test_client
