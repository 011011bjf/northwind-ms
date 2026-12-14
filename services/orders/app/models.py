"""Modelos del esquema `orders` (ver specs/003-orders/data-model.md)."""

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.db import SCHEMA


class Base(DeclarativeBase):
    pass


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("customer_id ~ '^[A-Z0-9]{5}$'", name="ck_orders_customer_id"),
        CheckConstraint(
            "required_date IS NULL OR required_date >= order_date", name="ck_orders_required_date"
        ),
        CheckConstraint(
            "shipped_date IS NULL OR shipped_date >= order_date", name="ck_orders_shipped_date"
        ),
        CheckConstraint("freight >= 0", name="ck_orders_freight"),
        Index("ix_orders_customer_id", "customer_id"),
        Index("ix_orders_order_date", "order_date"),
        {"schema": SCHEMA},
    )

    order_id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    # Sin clave foránea: el cliente vive en otro servicio (Principio II).
    customer_id: Mapped[str] = mapped_column(String(5), nullable=False)
    order_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    required_date: Mapped[dt.date | None] = mapped_column(Date)
    shipped_date: Mapped[dt.date | None] = mapped_column(Date)
    freight: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0"), server_default="0"
    )
    ship_name: Mapped[str | None] = mapped_column(String(40))
    ship_address: Mapped[str | None] = mapped_column(String(60))
    ship_city: Mapped[str | None] = mapped_column(String(15))
    ship_region: Mapped[str | None] = mapped_column(String(15))
    ship_postal_code: Mapped[str | None] = mapped_column(String(10))
    ship_country: Mapped[str | None] = mapped_column(String(15))

    lines: Mapped[list["OrderLine"]] = relationship(
        back_populates="order", order_by="OrderLine.product_id", lazy="raise"
    )


class OrderLine(Base):
    __tablename__ = "order_lines"
    __table_args__ = (
        CheckConstraint("product_id > 0", name="ck_order_lines_product_id"),
        CheckConstraint("unit_price >= 0", name="ck_order_lines_unit_price"),
        CheckConstraint("quantity > 0", name="ck_order_lines_quantity"),
        CheckConstraint("discount >= 0 AND discount <= 1", name="ck_order_lines_discount"),
        {"schema": SCHEMA},
    )

    order_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{SCHEMA}.orders.order_id", name="fk_order_lines_order_id"),
        primary_key=True,
    )
    # Sin clave foránea: el producto vive en otro servicio (Principio II).
    product_id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    discount: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("0"), server_default="0"
    )

    order: Mapped[Order] = relationship(back_populates="lines", lazy="raise")
