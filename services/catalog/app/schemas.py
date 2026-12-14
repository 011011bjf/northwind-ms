"""Esquemas Pydantic. Restricciones según specs/001-product-catalog/data-model.md."""

from decimal import Decimal
from typing import Annotated, ClassVar, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints, model_validator

T = TypeVar("T")

SMALLINT_MAX = 32767
MONEY_MAX = Decimal("99999999.99")

Money = Annotated[
    Decimal,
    Field(ge=0, le=MONEY_MAX, max_digits=10, decimal_places=2),
    PlainSerializer(lambda value: float(value), return_type=float, when_used="json"),
]
SmallCount = Annotated[int, Field(ge=0, le=SMALLINT_MAX)]
SmallId = Annotated[int, Field(ge=1, le=SMALLINT_MAX)]


def _text(max_length: int, *, required: bool = False):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1 if required else 0, max_length=max_length)
    ]


# ---------- Lecturas ----------


class _Read(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CategoryRead(_Read):
    category_id: int
    category_name: str
    description: str | None
    version: int


class SupplierRead(_Read):
    supplier_id: int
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


class ProductRead(_Read):
    product_id: int
    product_name: str
    supplier_id: int
    category_id: int
    quantity_per_unit: str | None
    unit_price: Money
    units_in_stock: int
    units_on_order: int
    reorder_level: int
    discontinued: bool
    version: int


class ProductDetail(ProductRead):
    category: CategoryRead
    supplier: SupplierRead


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


# ---------- Escritura ----------


class _Write(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Update(_Write):
    """PATCH: todos los campos son opcionales, pero se exige al menos uno y no se admite null en los obligatorios."""

    _non_nullable: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def _check_changes(self):
        if not self.model_fields_set:
            raise ValueError("Debe indicar al menos un campo para actualizar.")
        nulls = sorted(f for f in self.model_fields_set if f in self._non_nullable and getattr(self, f) is None)
        if nulls:
            raise ValueError(f"Los campos {', '.join(nulls)} no pueden ser nulos.")
        return self

    def changes(self) -> dict:
        return self.model_dump(exclude_unset=True)


class ProductCreate(_Write):
    product_name: _text(40, required=True)
    supplier_id: SmallId
    category_id: SmallId
    quantity_per_unit: _text(20) | None = None
    unit_price: Money = Decimal("0")
    units_in_stock: SmallCount = 0
    units_on_order: SmallCount = 0
    reorder_level: SmallCount = 0
    discontinued: bool = False


class ProductUpdate(_Update):
    _non_nullable = frozenset(
        {"product_name", "supplier_id", "category_id", "unit_price", "units_in_stock",
         "units_on_order", "reorder_level", "discontinued"}
    )

    product_name: _text(40, required=True) | None = None
    supplier_id: SmallId | None = None
    category_id: SmallId | None = None
    quantity_per_unit: _text(20) | None = None
    unit_price: Money | None = None
    units_in_stock: SmallCount | None = None
    units_on_order: SmallCount | None = None
    reorder_level: SmallCount | None = None
    discontinued: bool | None = None


class CategoryCreate(_Write):
    category_name: _text(15, required=True)
    description: str | None = None


class CategoryUpdate(_Update):
    _non_nullable = frozenset({"category_name"})

    category_name: _text(15, required=True) | None = None
    description: str | None = None


class SupplierCreate(_Write):
    company_name: _text(40, required=True)
    contact_name: _text(30) | None = None
    contact_title: _text(30) | None = None
    address: _text(60) | None = None
    city: _text(15) | None = None
    region: _text(15) | None = None
    postal_code: _text(10) | None = None
    country: _text(15) | None = None
    phone: _text(24) | None = None


class SupplierUpdate(_Update):
    _non_nullable = frozenset({"company_name"})

    company_name: _text(40, required=True) | None = None
    contact_name: _text(30) | None = None
    contact_title: _text(30) | None = None
    address: _text(60) | None = None
    city: _text(15) | None = None
    region: _text(15) | None = None
    postal_code: _text(10) | None = None
    country: _text(15) | None = None
    phone: _text(24) | None = None
