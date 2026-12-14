from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.cache import ListCache, get_cache
from app.concurrency import if_match_version
from app.crud import cached_page, create_row, get_or_404, paginate, set_etag, update_row
from app.db import get_session
from app.models import Supplier
from app.schemas import Page, SupplierCreate, SupplierRead, SupplierUpdate
from app.security import require_write_key

router = APIRouter(prefix="/suppliers", tags=["suppliers"])

SupplierId = Annotated[int, Path(ge=1)]


@router.get("", response_model=Page[SupplierRead])
def list_suppliers(
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    country: str | None = Query(None),
) -> dict:
    params = {"limit": limit, "offset": offset, "country": country}

    def build() -> dict:
        filters = [Supplier.country == country] if country is not None else []
        rows, total = paginate(session, Supplier, Supplier.supplier_id, filters, limit, offset)
        page = Page[SupplierRead](
            items=[SupplierRead.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
        )
        return page.model_dump(mode="json")

    return cached_page(cache, "suppliers", params, build)


@router.get("/{supplier_id}", response_model=SupplierRead)
def get_supplier(
    supplier_id: SupplierId, response: Response, session: Session = Depends(get_session)
) -> Supplier:
    supplier = get_or_404(session, Supplier, supplier_id, "Proveedor")
    set_etag(response, supplier.version)
    return supplier


@router.post(
    "", response_model=SupplierRead, status_code=201, dependencies=[Depends(require_write_key)]
)
def create_supplier(
    body: SupplierCreate,
    response: Response,
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
) -> Supplier:
    supplier = create_row(session, Supplier(**body.model_dump()))
    cache.invalidate("suppliers")
    set_etag(response, supplier.version)
    return supplier


@router.patch(
    "/{supplier_id}", response_model=SupplierRead, dependencies=[Depends(require_write_key)]
)
def update_supplier(
    supplier_id: SupplierId,
    body: SupplierUpdate,
    response: Response,
    expected_version: int = Depends(if_match_version),
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
) -> Supplier:
    supplier = update_row(
        session, Supplier, Supplier.supplier_id, supplier_id, expected_version, body.changes(), "Proveedor"
    )
    cache.invalidate("suppliers")
    set_etag(response, supplier.version)
    return supplier
