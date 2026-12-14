"""Tablas iniciales de pedidos: orders y order_lines.

Revision ID: 0001
Revises:
Create Date: 2026-12-14
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = "orders"


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column("order_id", sa.Integer, sa.Identity(always=False), primary_key=True),
        sa.Column("customer_id", sa.String(5), nullable=False),
        sa.Column("order_date", sa.Date, nullable=False),
        sa.Column("required_date", sa.Date),
        sa.Column("shipped_date", sa.Date),
        sa.Column("freight", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("ship_name", sa.String(40)),
        sa.Column("ship_address", sa.String(60)),
        sa.Column("ship_city", sa.String(15)),
        sa.Column("ship_region", sa.String(15)),
        sa.Column("ship_postal_code", sa.String(10)),
        sa.Column("ship_country", sa.String(15)),
        sa.CheckConstraint("customer_id ~ '^[A-Z0-9]{5}$'", name="ck_orders_customer_id"),
        sa.CheckConstraint(
            "required_date IS NULL OR required_date >= order_date", name="ck_orders_required_date"
        ),
        sa.CheckConstraint(
            "shipped_date IS NULL OR shipped_date >= order_date", name="ck_orders_shipped_date"
        ),
        sa.CheckConstraint("freight >= 0", name="ck_orders_freight"),
        schema=SCHEMA,
    )
    op.create_table(
        "order_lines",
        sa.Column("order_id", sa.Integer, nullable=False),
        sa.Column("product_id", sa.SmallInteger, nullable=False),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("quantity", sa.SmallInteger, nullable=False),
        sa.Column("discount", sa.Numeric(3, 2), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("order_id", "product_id", name="pk_order_lines"),
        sa.ForeignKeyConstraint(
            ["order_id"], [f"{SCHEMA}.orders.order_id"], name="fk_order_lines_order_id"
        ),
        sa.CheckConstraint("product_id > 0", name="ck_order_lines_product_id"),
        sa.CheckConstraint("unit_price >= 0", name="ck_order_lines_unit_price"),
        sa.CheckConstraint("quantity > 0", name="ck_order_lines_quantity"),
        sa.CheckConstraint("discount >= 0 AND discount <= 1", name="ck_order_lines_discount"),
        schema=SCHEMA,
    )
    op.create_index("ix_orders_customer_id", "orders", ["customer_id"], schema=SCHEMA)
    op.create_index("ix_orders_order_date", "orders", ["order_date"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_table("order_lines", schema=SCHEMA)
    op.drop_table("orders", schema=SCHEMA)
