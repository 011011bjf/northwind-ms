"""Acceso a datos del servicio de clientes."""

from collections.abc import Callable, Sequence
from typing import Any

from fastapi import Response
from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cache import ListCache
from app.concurrency import etag_for, version_mismatch
from app.errors import AppError
from app.models import Customer
from app.schemas import CUSTOMER_ID_PATTERN, normalize_customer_id


def paginate(
    session: Session, filters: Sequence[ColumnElement[bool]], limit: int, offset: int
) -> tuple[list[Customer], int]:
    total = session.scalar(select(func.count()).select_from(Customer).where(*filters)) or 0
    rows = session.scalars(
        select(Customer).where(*filters).order_by(Customer.customer_id).limit(limit).offset(offset)
    ).all()
    return list(rows), total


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


def escape_like(text: str) -> str:
    """Escapa `\\`, `%` y `_` para que el texto del usuario se busque como literal."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def not_found(customer_id: str) -> AppError:
    return AppError(404, "not_found", f"El cliente {customer_id} no existe.")


def normalize_or_404(raw_id: str) -> str:
    """Código normalizado; un formato inválido se trata como inexistente (research.md, punto 2)."""
    customer_id = normalize_customer_id(raw_id)
    if not CUSTOMER_ID_PATTERN.fullmatch(customer_id):
        raise not_found(raw_id[:20])
    return customer_id


def get_or_404(session: Session, raw_id: str) -> Customer:
    customer_id = normalize_or_404(raw_id)
    row = session.get(Customer, customer_id)
    if row is None:
        raise not_found(customer_id)
    return row


def set_etag(response: Response, version: int) -> None:
    response.headers["ETag"] = etag_for(version)


def create_row(session: Session, row: Customer) -> Customer:
    """INSERT directo: la clave primaria es la única comprobación libre de carreras (FR-004)."""
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        diag = getattr(getattr(exc, "orig", None), "diag", None)
        if getattr(diag, "constraint_name", None) == "pk_customers":
            message = f"Ya existe un cliente con el código {row.customer_id}."
            raise AppError(
                409, "conflict", message, [{"field": "customer_id", "message": message}]
            ) from exc
        raise
    return row


def update_row(
    session: Session, raw_id: str, expected_version: int, changes: dict[str, Any]
) -> Customer:
    """UPDATE atómico con control de versión (FR-008): 404 si no existe, 412 si cambió."""
    customer_id = normalize_or_404(raw_id)
    stmt = (
        update(Customer)
        .where(Customer.customer_id == customer_id, Customer.version == expected_version)
        .values(**changes, version=Customer.version + 1)
        .returning(Customer)
        .execution_options(synchronize_session=False)
    )
    row = session.execute(stmt).scalars().first()
    session.commit()
    if row is None:
        if session.get(Customer, customer_id) is None:
            raise not_found(customer_id)
        raise version_mismatch()
    return row
