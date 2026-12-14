"""Modelos del esquema `catalog` (ver specs/001-product-catalog/data-model.md)."""

from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.db import SCHEMA


class Base(DeclarativeBase):
    pass


def _smallint_pk(name: str) -> Mapped[int]:
    return mapped_column(name, SmallInteger, Identity(always=False), primary_key=True)


def _version() -> Mapped[int]:
    return mapped_column(Integer, nullable=False, default=1, server_default="1")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("category_name", name="uq_categories_category_name"),
        {"schema": SCHEMA},
    )

    category_id: Mapped[int] = _smallint_pk("category_id")
    category_name: Mapped[str] = mapped_column(String(15), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = _version()


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = {"schema": SCHEMA}

    supplier_id: Mapped[int] = _smallint_pk("supplier_id")
    company_name: Mapped[str] = mapped_column(String(40), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(30))
    contact_title: Mapped[str | None] = mapped_column(String(30))
    address: Mapped[str | None] = mapped_column(String(60))
    city: Mapped[str | None] = mapped_column(String(15))
    region: Mapped[str | None] = mapped_column(String(15))
    postal_code: Mapped[str | None] = mapped_column(String(10))
    country: Mapped[str | None] = mapped_column(String(15))
    phone: Mapped[str | None] = mapped_column(String(24))
    version: Mapped[int] = _version()


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("unit_price >= 0", name="ck_products_unit_price"),
        CheckConstraint("units_in_stock >= 0", name="ck_products_units_in_stock"),
        CheckConstraint("units_on_order >= 0", name="ck_products_units_on_order"),
        CheckConstraint("reorder_level >= 0", name="ck_products_reorder_level"),
        Index("ix_products_category_id", "category_id"),
        Index("ix_products_supplier_id", "supplier_id"),
        Index("ix_products_discontinued", "discontinued"),
        {"schema": SCHEMA},
    )

    product_id: Mapped[int] = _smallint_pk("product_id")
    product_name: Mapped[str] = mapped_column(String(40), nullable=False)
    supplier_id: Mapped[int] = mapped_column(
        SmallInteger,
        ForeignKey(f"{SCHEMA}.suppliers.supplier_id", name="fk_products_supplier_id"),
        nullable=False,
    )
    category_id: Mapped[int] = mapped_column(
        SmallInteger,
        ForeignKey(f"{SCHEMA}.categories.category_id", name="fk_products_category_id"),
        nullable=False,
    )
    quantity_per_unit: Mapped[str | None] = mapped_column(String(20))
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    units_in_stock: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default="0"
    )
    units_on_order: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default="0"
    )
    reorder_level: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default="0"
    )
    discontinued: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    version: Mapped[int] = _version()

    category: Mapped[Category] = relationship(lazy="raise")
    supplier: Mapped[Supplier] = relationship(lazy="raise")
