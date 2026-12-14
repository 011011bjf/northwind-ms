"""Tabla inicial de clientes.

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

SCHEMA = "customers"


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("customer_id", sa.String(5), nullable=False),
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
        sa.PrimaryKeyConstraint("customer_id", name="pk_customers"),
        sa.CheckConstraint("customer_id ~ '^[A-Z0-9]{5}$'", name="ck_customers_customer_id"),
        sa.CheckConstraint("company_name <> ''", name="ck_customers_company_name"),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_customers_lower_country", "customers", [sa.text("lower(country)")], schema=SCHEMA
    )
    op.create_index(
        "ix_customers_lower_city", "customers", [sa.text("lower(city)")], schema=SCHEMA
    )


def downgrade() -> None:
    op.drop_table("customers", schema=SCHEMA)
