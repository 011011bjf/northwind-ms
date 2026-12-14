import logging
import threading
import time
from decimal import Decimal

import httpx
import pytest

from app.clients import CATALOG, CUSTOMERS, Upstreams
from app.errors import AppError
from tests.fakes import FakeServices, customer_body, product_body


def make(fake: FakeServices, timeout: float = 2.0) -> Upstreams:
    return Upstreams(
        "http://customers.test", "http://catalog.test", timeout, transport=httpx.MockTransport(fake.handler)
    )


@pytest.fixture
def fake():
    return FakeServices()


def test_found_customer_and_products(fake):
    result = make(fake).validate("ALFKI", [1, 2])
    assert result.customer_id == "ALFKI"
    assert result.products[1].unit_price == Decimal("18.00") and result.products[1].discontinued is False
    assert result.products[2].unit_price == Decimal("19.00")


def test_missing_customer_and_product_are_none(fake):
    result = make(fake).validate("ZZZZZ", [1, 999])
    assert result.customer_id is None and result.products[999] is None and result.products[1] is not None


def test_discontinued_flag_is_read(fake):
    assert make(fake).validate("ALFKI", [5]).products[5].discontinued is True


def test_prices_are_rounded_to_two_decimals(fake):
    fake.products[7] = product_body(7, 21.3500004)
    assert make(fake).validate("ALFKI", [7]).products[7].unit_price == Decimal("21.35")


def test_each_distinct_product_is_requested_once_with_a_normalized_path(fake):
    make(fake).validate("ALFKI", [2, 1, 2, 1])
    assert sorted(fake.calls) == ["catalog.test/products/1", "catalog.test/products/2", "customers.test/customers/ALFKI"]


@pytest.mark.parametrize("mode", ["down", "error500", "badjson", "nofields", "redirect"])
@pytest.mark.parametrize("service,field", [("catalog", "products"), ("customers", "customer")])
def test_any_failure_is_a_503_that_names_the_service(fake, caplog, mode, service, field):
    fake.mode[service] = mode
    if service == "customers" and mode == "nofields":
        pass  # sin customer_id válido: también es un fallo del servicio
    with caplog.at_level(logging.WARNING), pytest.raises(AppError) as excinfo:
        make(fake).validate("ALFKI", [1])
    error = excinfo.value
    assert error.status_code == 503 and error.code == "dependency_unavailable"
    assert error.headers == {"Retry-After": "5"}
    assert (CUSTOMERS if service == "customers" else CATALOG) in error.message
    for leak in ("customers.test", "catalog.test", "http://", "500"):
        assert leak not in error.message


def test_a_redirect_is_not_followed(fake):
    fake.mode["catalog"] = "redirect"
    with pytest.raises(AppError):
        make(fake).validate("ALFKI", [1])
    assert not any("otro-sitio" in call for call in fake.calls)


def test_failure_has_priority_over_a_not_found(fake):
    fake.mode["catalog"] = "down"
    with pytest.raises(AppError) as excinfo:
        make(fake).validate("ZZZZZ", [1])  # el cliente no existe, pero el catálogo no responde
    assert excinfo.value.status_code == 503


def test_logs_do_not_contain_bodies_or_headers(fake, caplog):
    fake.mode["catalog"] = "badjson"
    with caplog.at_level(logging.WARNING), pytest.raises(AppError):
        make(fake).validate("ALFKI", [1])
    assert "no es json" not in caplog.text and "Location" not in caplog.text


def test_calls_run_in_parallel(fake):
    started: list[float] = []
    lock = threading.Lock()
    original = fake.handler

    def slow_handler(request):
        with lock:
            started.append(time.monotonic())
        time.sleep(0.2)
        return original(request)

    upstreams = Upstreams("http://customers.test", "http://catalog.test", 5, transport=httpx.MockTransport(slow_handler))
    began = time.monotonic()
    upstreams.validate("ALFKI", [1, 2, 3])
    assert time.monotonic() - began < 0.6  # 4 llamadas de 0,2 s: en serie serían 0,8 s


def test_slow_service_with_100_distinct_products_fails_within_the_total_deadline(fake):
    ids = fake.add_products(100)
    fake.mode["catalog"] = "slow"
    fake.slow_seconds = 1.5
    began = time.monotonic()
    with pytest.raises(AppError) as excinfo:
        make(fake, timeout=0.5).validate("ALFKI", ids)
    elapsed = time.monotonic() - began
    assert excinfo.value.status_code == 503
    assert elapsed < 2.0, f"la fase tardó {elapsed:.2f}s; el plazo total era 0,5 s"


def test_pending_calls_are_abandoned_after_the_first_failure(fake):
    ids = fake.add_products(100)
    fake.mode["catalog"] = "error500"
    with pytest.raises(AppError):
        make(fake).validate("ALFKI", ids)
    time.sleep(0.2)
    assert len([c for c in fake.calls if "products" in c]) < 100


def test_malformed_identifiers_never_reach_the_path(fake):
    upstreams = make(fake)
    for bad in ("../x", "alfki", "ALFK", "ALFKI/"):
        with pytest.raises(ValueError):
            upstreams._fetch_customer(bad)
    for bad in (0, -1, 32768, True):
        with pytest.raises(ValueError):
            upstreams._fetch_product(bad)
    assert fake.calls == []


@pytest.mark.parametrize("bad", [{"unit_price": -1, "discontinued": False}, {"unit_price": "18", "discontinued": False},
                                 {"unit_price": 18, "discontinued": "no"}, {"unit_price": 1e12, "discontinued": False},
                                 {"unit_price": True, "discontinued": False}])
def test_invalid_product_fields_are_a_service_failure(fake, bad):
    fake.products[8] = {**product_body(8), **bad}
    with pytest.raises(AppError):
        make(fake).validate("ALFKI", [8])


def test_non_object_body_is_a_service_failure(fake):
    def handler(request):
        return httpx.Response(200, json=[1, 2, 3])

    with pytest.raises(AppError):
        Upstreams("http://customers.test", "http://catalog.test", 2, transport=httpx.MockTransport(handler)).validate("ALFKI", [1])


def test_customer_canonical_code_is_taken_from_the_response(fake):
    fake.customers["ALFKI"] = customer_body("ALFKI")
    assert make(fake).validate("ALFKI", [1]).customer_id == "ALFKI"
