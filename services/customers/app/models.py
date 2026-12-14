"""Modelo del esquema `customers` (ver specs/002-customers/data-model.md)."""

from sqlalchemy import CheckConstraint, Index, Integer, String, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db import SCHEMA


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint("customer_id ~ '^[A-Z0-9]{5}$'", name="ck_customers_customer_id"),
        CheckConstraint("company_name <> ''", name="ck_customers_company_name"),
        Index("ix_customers_lower_country", text("lower(country)")),
        Index("ix_customers_lower_city", text("lower(city)")),
        {"schema": SCHEMA},
    )

    customer_id: Mapped[str] = mapped_column(String(5), primary_key=True)
    company_name: Mapped[str] = mapped_column(String(40), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(30))
    contact_title: Mapped[str | None] = mapped_column(String(30))
    address: Mapped[str | None] = mapped_column(String(60))
    city: Mapped[str | None] = mapped_column(String(15))
    region: Mapped[str | None] = mapped_column(String(15))
    postal_code: Mapped[str | None] = mapped_column(String(10))
    country: Mapped[str | None] = mapped_column(String(15))
    phone: Mapped[str | None] = mapped_column(String(24))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
