"""Importes de línea y total del pedido (research.md, punto 3).

Una sola fórmula, con `Decimal` y redondeo half-up; las consultas de listado usan la misma
en SQL (`round(numeric)` redondea half-up para valores positivos).
"""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

CENTS = Decimal("0.01")


def line_amount(unit_price: Decimal, quantity: int, discount: Decimal) -> Decimal:
    """round(unit_price × quantity × (1 − discount), 2)."""
    raw = Decimal(unit_price) * Decimal(quantity) * (Decimal(1) - Decimal(discount))
    return raw.quantize(CENTS, rounding=ROUND_HALF_UP)


def order_total(amounts: Iterable[Decimal]) -> Decimal:
    """Suma de los importes de línea ya redondeados."""
    return sum(amounts, Decimal("0.00")).quantize(CENTS, rounding=ROUND_HALF_UP)
