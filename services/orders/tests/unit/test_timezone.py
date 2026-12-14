import datetime as dt

import pytest
from pydantic import ValidationError

from app import schemas
from app.config import Settings

# 02:00 UTC del 15 de diciembre = 21:00 del 14 en Bogotá (UTC-5)
LATE_EVENING_UTC = dt.datetime(2026, 12, 15, 2, 0, tzinfo=dt.timezone.utc)


@pytest.fixture(autouse=True)
def _restore_timezone():
    yield
    schemas.set_business_timezone("UTC")


def _freeze(monkeypatch, moment: dt.datetime = LATE_EVENING_UTC) -> None:
    monkeypatch.setattr(schemas, "_utcnow", lambda: moment)


def test_default_is_utc(monkeypatch):
    _freeze(monkeypatch)
    schemas.set_business_timezone("UTC")
    assert schemas.today() == dt.date(2026, 12, 15)


def test_today_follows_the_business_timezone(monkeypatch):
    _freeze(monkeypatch)
    schemas.set_business_timezone("America/Bogota")
    assert schemas.today() == dt.date(2026, 12, 14)


def test_a_timezone_ahead_of_utc_moves_the_date_forward(monkeypatch):
    _freeze(monkeypatch, dt.datetime(2026, 12, 14, 20, 0, tzinfo=dt.timezone.utc))
    schemas.set_business_timezone("Asia/Tokyo")
    assert schemas.today() == dt.date(2026, 12, 15)


def test_required_date_of_the_local_today_is_valid_in_the_evening(monkeypatch):
    _freeze(monkeypatch)
    schemas.set_business_timezone("America/Bogota")
    order = schemas.OrderCreate(
        customer_id="alfki",
        lines=[{"product_id": 1, "quantity": 1}],
        required_date=dt.date(2026, 12, 14),
    )
    assert order.required_date == dt.date(2026, 12, 14)


def test_required_date_before_the_local_today_is_rejected(monkeypatch):
    _freeze(monkeypatch)
    schemas.set_business_timezone("America/Bogota")
    with pytest.raises(ValidationError):
        schemas.OrderCreate(
            customer_id="alfki",
            lines=[{"product_id": 1, "quantity": 1}],
            required_date=dt.date(2026, 12, 13),
        )


def test_unknown_timezone_is_rejected():
    with pytest.raises(ValueError):
        schemas.set_business_timezone("Mars/Olympus")


def test_settings_default_and_validation(monkeypatch):
    base = dict(
        DATABASE_URL="postgresql://u:p@h/db",
        REDIS_URL="redis://h",
        WRITE_API_KEY="k",
        CUSTOMERS_BASE_URL="http://c:8001",
        CATALOG_BASE_URL="http://p:8000",
    )
    for key, value in base.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("BUSINESS_TIMEZONE", raising=False)
    assert Settings(_env_file=None).business_timezone == "UTC"

    monkeypatch.setenv("BUSINESS_TIMEZONE", "America/Bogota")
    assert Settings(_env_file=None).business_timezone == "America/Bogota"

    monkeypatch.setenv("BUSINESS_TIMEZONE", "Mars/Olympus")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
