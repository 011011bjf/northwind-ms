"""Acceso a datos genérico y compartido por los tres recursos."""

from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from fastapi import Response
from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cache import ListCache
from app.concurrency import etag_for, version_mismatch
from app.errors import AppError

ModelT = TypeVar("ModelT")


def paginate(
    session: Session,
    model: type[ModelT],
    order_by: Any,
    filters: Sequence[ColumnElement[bool]],
    limit: int,
    offset: int,
) -> tuple[list[ModelT], int]:
    total = session.scalar(select(func.count()).select_from(model).where(*filters)) or 0
    rows = session.scalars(
        select(model).where(*filters).order_by(order_by).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def cached_page(
    cache: ListCache,
    resource: str,
    params: dict[str, Any],
    build: Callable[[], dict],
) -> dict:
    """Devuelve el listado desde la caché o lo construye y lo guarda."""
    found = cache.lookup(resource, params)
    if found.value is not None:
        return found.value
    page = build()
    cache.store(found.key, page)  # con la clave de la consulta: ver ListCache.lookup
    return page


SMALLINT_MAX = 32767


def get_or_404(session: Session, model: type[ModelT], pk: int, label: str) -> ModelT:
    if pk > SMALLINT_MAX:  # ningún identificador puede ser mayor: evita un error de rango en PostgreSQL
        raise not_found(label, pk)
    row = session.get(model, pk)
    if row is None:
        raise not_found(label, pk)
    return row


def not_found(label: str, pk: int) -> AppError:
    return AppError(404, "not_found", f"{label} {pk} no existe.")


def set_etag(response: Response, version: int) -> None:
    response.headers["ETag"] = etag_for(version)


# Restricciones de la base de datos -> respuesta HTTP clara (FR-007, FR-008)
_CONSTRAINT_ERRORS: dict[str, tuple[int, str, str | None, str]] = {
    "uq_categories_category_name": (409, "conflict", "category_name", "Ya existe una categoría con ese nombre."),
    "fk_products_category_id": (422, "validation_error", "category_id", "La categoría indicada no existe."),
    "fk_products_supplier_id": (422, "validation_error", "supplier_id", "El proveedor indicado no existe."),
}


def translate_db_error(exc: Exception) -> AppError | None:
    """Convierte violaciones conocidas de restricciones en errores de cliente; None si no se reconoce."""
    diag = getattr(getattr(exc, "orig", None), "diag", None)
    known = _CONSTRAINT_ERRORS.get(getattr(diag, "constraint_name", None) or "")
    if known is None:
        return None
    status_code, code, field, message = known
    details = [{"field": field, "message": message}] if field else None
    return AppError(status_code, code, message, details)


def create_row(session: Session, row: Any) -> Any:
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise translate_db_error(exc) or exc from exc
    return row


def update_row(
    session: Session,
    model: Any,
    pk_column: Any,
    pk: int,
    expected_version: int,
    changes: dict[str, Any],
    label: str,
) -> Any:
    """UPDATE atómico con control de versión (FR-011): 404 si no existe, 412 si cambió."""
    if pk > SMALLINT_MAX:
        raise not_found(label, pk)
    stmt = (
        update(model)
        .where(pk_column == pk, model.version == expected_version)
        .values(**changes, version=model.version + 1)
        .returning(model)
        .execution_options(synchronize_session=False)
    )
    try:
        row = session.execute(stmt).scalars().first()
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise translate_db_error(exc) or exc from exc
    if row is None:
        if session.get(model, pk) is None:
            raise not_found(label, pk)
        raise version_mismatch()
    return row
