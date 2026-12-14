import pytest
from pydantic import ValidationError

from app.config import Settings


def _env(monkeypatch, **values):
    for key in ("DATABASE_URL", "REDIS_URL", "WRITE_API_KEY", "CACHE_TTL_SECONDS",
                "DB_CONNECT_TIMEOUT_SECONDS", "REDIS_TIMEOUT_SECONDS"):
        monkeypatch.delenv(key, raising=False)
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_fails_without_required_variables(monkeypatch):
    _env(monkeypatch)
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)
    missing = {err["loc"][0] for err in excinfo.value.errors()}
    assert {"database_url", "redis_url", "write_api_key"} <= missing


def test_applies_defaults(monkeypatch):
    _env(monkeypatch, DATABASE_URL="postgresql://u:p@h/db", REDIS_URL="redis://h", WRITE_API_KEY="k")
    settings = Settings(_env_file=None)
    assert settings.cache_ttl_seconds == 30
    assert settings.db_connect_timeout_seconds == 3
    assert settings.redis_timeout_seconds == 0.5
    assert settings.write_api_key.get_secret_value() == "k"


@pytest.mark.parametrize("name", ["CACHE_TTL_SECONDS", "DB_CONNECT_TIMEOUT_SECONDS", "REDIS_TIMEOUT_SECONDS"])
@pytest.mark.parametrize("value", ["0", "-1"])
def test_rejects_non_positive_numbers(monkeypatch, name, value):
    _env(monkeypatch, DATABASE_URL="postgresql://u:p@h/db", REDIS_URL="redis://h", WRITE_API_KEY="k", **{name: value})
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_rejects_empty_write_key(monkeypatch):
    _env(monkeypatch, DATABASE_URL="postgresql://u:p@h/db", REDIS_URL="redis://h", WRITE_API_KEY="")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_secret_is_not_leaked_in_repr(monkeypatch):
    _env(monkeypatch, DATABASE_URL="postgresql://u:p@h/db", REDIS_URL="redis://h", WRITE_API_KEY="top-secret")
    assert "top-secret" not in repr(Settings(_env_file=None))
