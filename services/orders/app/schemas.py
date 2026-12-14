"""Esquemas Pydantic. Restricciones según specs/003-orders/data-model.md."""

import datetime as dt
import re
from decimal import Decimal
from typing import Annotated, Generic, TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    field_validator,
)

T = TypeVar("T")

SMALLINT_MAX = 32767
MONEY_MAX = Decimal("99999999.99")
MAX_LINES = 100
CUSTOMER_ID_PATTERN = re.compile(r"^[A-Z0-9]{5}$")

_AS_NUMBER = PlainSerializer(lambda value: float(value), return_type=float, when_used="json")

# Importes de entrada: hasta dos decimales (más se rechazan, no se redondean en silencio).
Money = Annotated[
    Decimal, Field(ge=0, le=MONEY_MAX, max_digits=10, decimal_places=2), _AS_NUMBER
]
Discount = Annotated[Decimal, Field(ge=0, le=1, max_digits=3, decimal_places=2), _AS_NUMBER]
# Importes calculados: solo salida.
Amount = Annotated[Decimal, _AS_NUMBER]
ProductId = Annotated[int, Field(ge=1, le=SMALLINT_MAX)]
Quantity = Annotated[int, Field(ge=1, le=SMALLINT_MAX)]


def normalize_customer_id(value: str) -> str:
    """Código sin espacios en los extremos y, si es ASCII, en mayúsculas.

    `str.upper()` convierte algunas letras no ASCII en ASCII ('ß' -> 'SS', 'ı' -> 'I'): sin esta
    guarda, 'ABCß' se aceptaría como el código 'ABCSS'. Un valor con caracteres no ASCII se deja
    tal cual y falla el patrón de cinco caracteres alfanuméricos ASCII.
    """
    cleaned = value.strip()
    return cleaned.upper() if cleaned.isascii() else cleaned


def _clean_customer_id(value: object) -> object:
    return normalize_customer_id(value) if isinstance(value, str) else value


def _blank_to_none(value: object) -> object:
    """Un texto opcional vacío o solo con espacios equivale a «sin valor»."""
    if isinstance(value, str):
        return value.strip() or None
    return value


def _optional(max_length: int):
    # La restricción va sobre el `str` interno: sobre `str | None` fallaría al validar None.
    return Annotated[
        Annotated[str, StringConstraints(max_length=max_length)] | None,
        BeforeValidator(_blank_to_none),
    ]


CustomerId = Annotated[
    str,
    BeforeValidator(_clean_customer_id),
    StringConstraints(pattern=r"^[A-Z0-9]{5}$"),
    Field(description="Cinco caracteres alfanuméricos; se guarda en mayúsculas"),
]
ShipName = _optional(40)
ShipAddress = _optional(60)
ShipCity = _optional(15)
ShipRegion = _optional(15)
ShipPostalCode = _optional(10)
ShipCountry = _optional(15)


_business_zone: ZoneInfo = ZoneInfo("UTC")


def set_business_timezone(name: str) -> None:
    """Fija la zona horaria del negocio (la configura `create_app`); lanza ValueError si no existe."""
    global _business_zone
    try:
        _business_zone = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ValueError(f"Zona horaria desconocida: {name}") from exc


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def today() -> dt.date:
    """Fecha de pedido: el día actual en la zona horaria del negocio (UTC por defecto).

    Con una zona al oeste de UTC, la fecha local de la tarde-noche va un día por detrás de la UTC;
    usar la local evita rechazar `required_date` válidas (research.md, punto 4).
    """
    return _utcnow().astimezone(_business_zone).date()


# ---------- Lecturas ----------


class OrderLineRead(BaseModel):
    product_id: int
    unit_price: Amount
    quantity: int
    discount: Amount
    line_amount: Amount


class OrderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_id: int
    customer_id: str
    order_date: dt.date
    required_date: dt.date | None
    shipped_date: dt.date | None
    freight: Amount
    ship_name: str | None
    ship_address: str | None
    ship_city: str | None
    ship_region: str | None
    ship_postal_code: str | None
    ship_country: str | None
    line_count: int
    total_amount: Amount


class OrderRead(OrderSummary):
    lines: list[OrderLineRead]


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


# ---------- Escritura ----------


class _Write(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OrderLineCreate(_Write):
    """El precio no se admite: lo fija el catálogo (FR-006)."""

    product_id: ProductId
    quantity: Quantity
    discount: Discount = Decimal("0")


class OrderCreate(_Write):
    customer_id: CustomerId
    lines: list[OrderLineCreate] = Field(min_length=1, max_length=MAX_LINES)
    required_date: dt.date | None = None
    freight: Money = Decimal("0")
    ship_name: ShipName = None
    ship_address: ShipAddress = None
    ship_city: ShipCity = None
    ship_region: ShipRegion = None
    ship_postal_code: ShipPostalCode = None
    ship_country: ShipCountry = None

    @field_validator("lines")
    @classmethod
    def _no_repeated_products(cls, lines: list[OrderLineCreate]) -> list[OrderLineCreate]:
        seen: set[int] = set()
        repeated = sorted({ln.product_id for ln in lines if ln.product_id in seen or seen.add(ln.product_id)})
        if repeated:
            raise ValueError(
                "Un producto no puede repetirse en el pedido: " + ", ".join(map(str, repeated)) + "."
            )
        return lines

    @field_validator("required_date")
    @classmethod
    def _not_in_the_past(cls, value: dt.date | None) -> dt.date | None:
        if value is not None and value < today():
            raise ValueError("La fecha requerida no puede ser anterior a la fecha del pedido (hoy, en la zona horaria del negocio).")
        return value
