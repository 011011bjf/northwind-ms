"""Tablas iniciales del catálogo: categories, suppliers y products.

Revision ID: 0001
Revises:
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = "catalog"


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("category_id", sa.SmallInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("category_name", sa.String(15), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.UniqueConstraint("category_name", name="uq_categories_category_name"),
        schema=SCHEMA,
    )
    op.create_table(
        "suppliers",
        sa.Column("supplier_id", sa.SmallInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("company_name", sa.String(40), nullable=False),
        sa.Column("contact_name", sa.String(30)),
        sa.Column("contact_title", sa.String(30)),
        sa.Column("address", sa.String(60)),
        sa.Column("city", sa.String(15)),
        sa.Column("region", sa.String(15)),
        sa.Column("postal_code", sa.String(10)),
        sa.Column("country", sa.String(15)),
        sa.Column("phone", sa.String(24)),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        schema=SCHEMA,
    )
    op.create_table(
        "products",
        sa.Column("product_id", sa.SmallInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("product_name", sa.String(40), nullable=False),
        sa.Column("supplier_id", sa.SmallInteger, nullable=False),
        sa.Column("category_id", sa.SmallInteger, nullable=False),
        sa.Column("quantity_per_unit", sa.String(20)),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("units_in_stock", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("units_on_order", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("reorder_level", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("discontinued", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.ForeignKeyConstraint(
            ["supplier_id"], [f"{SCHEMA}.suppliers.supplier_id"], name="fk_products_supplier_id"
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], [f"{SCHEMA}.categories.category_id"], name="fk_products_category_id"
        ),
        sa.CheckConstraint("unit_price >= 0", name="ck_products_unit_price"),
        sa.CheckConstraint("units_in_stock >= 0", name="ck_products_units_in_stock"),
        sa.CheckConstraint("units_on_order >= 0", name="ck_products_units_on_order"),
        sa.CheckConstraint("reorder_level >= 0", name="ck_products_reorder_level"),
        schema=SCHEMA,
    )
    op.create_index("ix_products_category_id", "products", ["category_id"], schema=SCHEMA)
    op.create_index("ix_products_supplier_id", "products", ["supplier_id"], schema=SCHEMA)
    op.create_index("ix_products_discontinued", "products", ["discontinued"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_table("products", schema=SCHEMA)
    op.drop_table("suppliers", schema=SCHEMA)
    op.drop_table("categories", schema=SCHEMA)
