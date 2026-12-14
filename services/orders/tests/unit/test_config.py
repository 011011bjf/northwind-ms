import pytest
from pydantic import ValidationError

from app.config import Settings

BASE = dict(
    DATABASE_URL="postgresql://u:p@h/db",
    REDIS_URL="redis://h",
    WRITE_API_KEY="k",
    CUSTOMERS_BASE_URL="http://customers:8001",
    CATALOG_BASE_URL="http://catalog:8000/",
)
ALL_KEYS = (*BASE, "CACHE_TTL_SECONDS", "DB_CONNECT_TIMEOUT_SECONDS", "REDIS_TIMEOUT_SECONDS", "UPSTREAM_TIMEOUT_SECONDS")


def _env(monkeypatch, **values):
    for key in ALL_KEYS:
        monkeypatch.delenv(key, raising=False)
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_fails_without_required_variables(monkeypatch):
    _env(monkeypatch)
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)
    missing = {err["loc"][0] for err in excinfo.value.errors()}
    assert {"database_url", "redis_url", "write_api_key", "customers_base_url", "catalog_base_url"} <= missing


def test_applies_defaults_and_trims_trailing_slash(monkeypatch):
    _env(monkeypatch, **BASE)
    settings = Settings(_env_file=None)
    assert settings.cache_ttl_seconds == 30
    assert settings.db_connect_timeout_seconds == 3
    assert settings.redis_timeout_seconds == 0.5
    assert settings.upstream_timeout_seconds == 2
    assert settings.customers_base_url == "http://customers:8001"
    assert settings.catalog_base_url == "http://catalog:8000"
    assert settings.write_api_key.get_secret_value() == "k"


@pytest.mark.parametrize(
    "name", ["CACHE_TTL_SECONDS", "DB_CONNECT_TIMEOUT_SECONDS", "REDIS_TIMEOUT_SECONDS", "UPSTREAM_TIMEOUT_SECONDS"]
)
@pytest.mark.parametrize("value", ["0", "-1"])
def test_rejects_non_positive_numbers(monkeypatch, name, value):
    _env(monkeypatch, **BASE, **{name: value})
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize("name", ["CUSTOMERS_BASE_URL", "CATALOG_BASE_URL"])
@pytest.mark.parametrize("value", ["customers:8001", "ftp://h", "file:///etc/passwd", ""])
def test_rejects_addresses_that_are_not_http(monkeypatch, name, value):
    _env(monkeypatch, **{**BASE, name: value})
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_rejects_empty_write_key(monkeypatch):
    _env(monkeypatch, **{**BASE, "WRITE_API_KEY": ""})
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_secret_is_not_leaked_in_repr(monkeypatch):
    _env(monkeypatch, **{**BASE, "WRITE_API_KEY": "top-secret"})
    assert "top-secret" not in repr(Settings(_env_file=None))
