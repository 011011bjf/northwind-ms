"""Acceso a datos del servicio de pedidos."""

import datetime as dt
from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session, selectinload

from app.cache import ListCache
from app.errors import AppError
from app.models import Order, OrderLine
from app.pricing import line_amount, order_total
from app.schemas import OrderCreate, OrderLineRead, OrderRead, OrderSummary

INT_MAX = 2_147_483_647  # un número mayor no puede existir: se trata como inexistente


def not_found(order_id: int) -> AppError:
    return AppError(404, "not_found", f"El pedido {order_id} no existe.")


def cached_page(
    cache: ListCache, resource: str, params: dict[str, Any], build: Callable[[], dict]
) -> dict:
    """Devuelve el listado desde la caché o lo construye y lo guarda."""
    found = cache.lookup(resource, params)
    if found.value is not None:
        return found.value
    page = build()
    cache.store(found.key, page)  # con la clave de la consulta: ver ListCache.lookup
    return page


def _totals_subquery():
    """`line_count` y `total_amount` por pedido, con la misma fórmula que `pricing.py`."""
    amount = func.round(OrderLine.unit_price * OrderLine.quantity * (1 - OrderLine.discount), 2)
    return (
        select(
            OrderLine.order_id.label("order_id"),
            func.count().label("line_count"),
            func.sum(amount).label("total_amount"),
        )
        .group_by(OrderLine.order_id)
        .subquery()
    )


def list_orders(
    session: Session, filters: Sequence[ColumnElement[bool]], limit: int, offset: int
) -> tuple[list[OrderSummary], int]:
    total = session.scalar(select(func.count()).select_from(Order).where(*filters)) or 0
    totals = _totals_subquery()
    rows = session.execute(
        select(
            Order,
            func.coalesce(totals.c.line_count, 0),
            func.coalesce(totals.c.total_amount, 0),
        )
        .outerjoin(totals, totals.c.order_id == Order.order_id)
        .where(*filters)
        .order_by(Order.order_id)
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        OrderSummary.model_validate(
            {
                **{c.key: getattr(order, c.key) for c in Order.__table__.columns},
                "line_count": line_count,
                "total_amount": Decimal(total_amount),
            }
        )
        for order, line_count, total_amount in rows
    ]
    return items, total


def to_read(order: Order) -> OrderRead:
    """Pedido con sus líneas ordenadas por producto, importes de línea y total."""
    lines = sorted(order.lines, key=lambda ln: ln.product_id)
    read_lines = [
        OrderLineRead(
            product_id=ln.product_id,
            unit_price=ln.unit_price,
            quantity=ln.quantity,
            discount=ln.discount,
            line_amount=line_amount(ln.unit_price, ln.quantity, ln.discount),
        )
        for ln in lines
    ]
    return OrderRead.model_validate(
        {
            **{c.key: getattr(order, c.key) for c in Order.__table__.columns},
            "line_count": len(read_lines),
            "total_amount": order_total(ln.line_amount for ln in read_lines),
            "lines": read_lines,
        }
    )


def get_order(session: Session, order_id: int) -> OrderRead:
    if order_id > INT_MAX:
        raise not_found(order_id)
    order = session.scalars(
        select(Order).options(selectinload(Order.lines)).where(Order.order_id == order_id)
    ).first()
    if order is None:
        raise not_found(order_id)
    return to_read(order)


def create_order(
    session: Session,
    body: OrderCreate,
    customer_id: str,
    prices: dict[int, Decimal],
    order_date: dt.date,
) -> OrderRead:
    """Guarda la cabecera y todas las líneas en una sola transacción (FR-008)."""
    order = Order(
        customer_id=customer_id,
        order_date=order_date,
        required_date=body.required_date,
        shipped_date=None,
        freight=body.freight,
        ship_name=body.ship_name,
        ship_address=body.ship_address,
        ship_city=body.ship_city,
        ship_region=body.ship_region,
        ship_postal_code=body.ship_postal_code,
        ship_country=body.ship_country,
    )
    order.lines = [
        OrderLine(
            product_id=ln.product_id,
            unit_price=prices[ln.product_id],
            quantity=ln.quantity,
            discount=ln.discount,
        )
        for ln in body.lines
    ]
    session.add(order)
    try:
        session.commit()
    except Exception:
        session.rollback()
        raise
    return to_read(order)
