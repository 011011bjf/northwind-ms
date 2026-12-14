from decimal import Decimal

import pytest

from app.pricing import line_amount, order_total

D = Decimal


def test_line_without_discount():
    assert line_amount(D("14.00"), 12, D("0")) == D("168.00")


def test_line_with_discount():
    assert line_amount(D("9.80"), 10, D("0.15")) == D("83.30")


@pytest.mark.parametrize(
    "price,qty,disc,expected",
    [
        (D("0.05"), 1, D("0.10"), D("0.05")),   # 0.045 -> 0.05 (half-up)
        (D("0.15"), 1, D("0.10"), D("0.14")),   # 0.135 -> 0.14
        (D("10.00"), 1, D("0.005"), D("9.95")),  # 9.95 exacto
        (D("0.01"), 1, D("0.50"), D("0.01")),   # 0.005 -> 0.01
    ],
)
def test_half_up_rounding_at_the_boundary(price, qty, disc, expected):
    assert line_amount(price, qty, disc) == expected


def test_extreme_quantities():
    assert line_amount(D("1.00"), 1, D("0")) == D("1.00")
    assert line_amount(D("99999999.99"), 32767, D("0")) == D("99999999.99") * 32767


def test_full_discount_is_free():
    assert line_amount(D("50.00"), 3, D("1")) == D("0.00")


def test_total_adds_rounded_lines():
    lines = [line_amount(D("0.15"), 1, D("0.10")), line_amount(D("0.05"), 1, D("0.10"))]
    assert order_total(lines) == D("0.19")


def test_empty_total_is_zero():
    assert order_total([]) == D("0.00")
