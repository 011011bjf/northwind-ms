import pytest
from app.config import Settings
from pydantic import ValidationError

from tests.conftest import KEYS, make_settings, valid_values

REQUIRED = [
    "catalog_base_url",
    "customers_base_url",
    "orders_base_url",
    "catalog_write_api_key",
    "customers_write_api_key",
    "orders_write_api_key",
]


@pytest.mark.parametrize("missing", REQUIRED)
def test_fails_at_startup_when_a_required_variable_is_missing(monkeypatch, missing):
    for name in REQUIRED:
        monkeypatch.delenv(name.upper(), raising=False)
    values = {key: value for key, value in valid_values().items() if key != missing}
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)


def test_rejects_an_invalid_service_url():
    with pytest.raises(ValidationError):
        make_settings(catalog_base_url="no es una url")


def test_strips_the_trailing_slash_of_base_urls():
    settings = make_settings(orders_base_url="http://orders.interno:8002/")
    assert settings.orders_base_url == "http://orders.interno:8002"


def test_write_keys_are_secret_and_not_empty():
    settings = make_settings()
    assert KEYS["catalog"] not in repr(settings)
    assert settings.catalog_write_api_key.get_secret_value() == KEYS["catalog"]
    with pytest.raises(ValidationError):
        make_settings(orders_write_api_key="")


def test_defaults_for_timeout_and_body_limit():
    settings = Settings(
        _env_file=None,
        catalog_base_url="http://a:1",
        customers_base_url="http://b:2",
        orders_base_url="http://c:3",
        catalog_write_api_key="x",
        customers_write_api_key="y",
        orders_write_api_key="z",
    )
    assert settings.upstream_timeout_seconds == 2
    assert settings.max_body_bytes == 262144
    assert settings.catalog_public_url is None


@pytest.mark.parametrize("field", ["upstream_timeout_seconds", "max_body_bytes"])
def test_timeout_and_body_limit_must_be_positive(field):
    with pytest.raises(ValidationError):
        make_settings(**{field: 0})
