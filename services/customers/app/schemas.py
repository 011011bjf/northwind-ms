"""Esquemas Pydantic. Restricciones según specs/002-customers/data-model.md."""

import re
from typing import Annotated, ClassVar, Generic, TypeVar

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

T = TypeVar("T")

CUSTOMER_ID_PATTERN = re.compile(r"^[A-Z0-9]{5}$")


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
    """Un texto opcional vacío o solo con espacios equivale a «sin valor» (research.md, punto 5)."""
    if isinstance(value, str):
        return value.strip() or None
    return value


CustomerId = Annotated[
    str,
    BeforeValidator(_clean_customer_id),
    StringConstraints(pattern=r"^[A-Z0-9]{5}$"),
    Field(description="Cinco caracteres alfanuméricos; se guarda en mayúsculas"),
]
CompanyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


def _optional(max_length: int):
    # La restricción va sobre el `str` interno: sobre `str | None` fallaría al validar None.
    return Annotated[
        Annotated[str, StringConstraints(max_length=max_length)] | None, BeforeValidator(_blank_to_none)
    ]


ContactName = _optional(30)
ContactTitle = _optional(30)
Address = _optional(60)
City = _optional(15)
Region = _optional(15)
PostalCode = _optional(10)
Country = _optional(15)
Phone = _optional(24)


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    customer_id: str
    company_name: str
    contact_name: str | None
    contact_title: str | None
    address: str | None
    city: str | None
    region: str | None
    postal_code: str | None
    country: str | None
    phone: str | None
    version: int


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class _Write(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CustomerCreate(_Write):
    customer_id: CustomerId
    company_name: CompanyName
    contact_name: ContactName = None
    contact_title: ContactTitle = None
    address: Address = None
    city: City = None
    region: Region = None
    postal_code: PostalCode = None
    country: Country = None
    phone: Phone = None


class CustomerUpdate(_Write):
    """PATCH: todos los campos son opcionales, pero se exige al menos uno. El código no se envía."""

    _non_nullable: ClassVar[frozenset[str]] = frozenset({"company_name"})

    company_name: CompanyName | None = None
    contact_name: ContactName = None
    contact_title: ContactTitle = None
    address: Address = None
    city: City = None
    region: Region = None
    postal_code: PostalCode = None
    country: Country = None
    phone: Phone = None

    @model_validator(mode="after")
    def _check_changes(self):
        if not self.model_fields_set:
            raise ValueError("Debe indicar al menos un campo para actualizar.")
        nulls = sorted(
            f for f in self.model_fields_set if f in self._non_nullable and getattr(self, f) is None
        )
        if nulls:
            raise ValueError(f"Los campos {', '.join(nulls)} no pueden ser nulos.")
        return self

    def changes(self) -> dict:
        return self.model_dump(exclude_unset=True)
