from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.cache import ListCache, get_cache
from app.concurrency import if_match_version
from app.crud import SMALLINT_MAX, cached_page, create_row, not_found, paginate, set_etag, update_row
from app.db import get_session
from app.models import Product
from app.schemas import Page, ProductCreate, ProductDetail, ProductRead, ProductUpdate
from app.security import require_write_key

router = APIRouter(prefix="/products", tags=["products"])

ProductId = Annotated[int, Path(ge=1)]


@router.get("", response_model=Page[ProductRead])
def list_products(
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    category_id: int | None = Query(None, ge=1, le=SMALLINT_MAX),
    supplier_id: int | None = Query(None, ge=1, le=SMALLINT_MAX),
    discontinued: bool | None = Query(None),
) -> dict:
    params = {
        "limit": limit,
        "offset": offset,
        "category_id": category_id,
        "supplier_id": supplier_id,
        "discontinued": discontinued,
    }

    def build() -> dict:
        filters = []
        if category_id is not None:
            filters.append(Product.category_id == category_id)
        if supplier_id is not None:
            filters.append(Product.supplier_id == supplier_id)
        if discontinued is not None:
            filters.append(Product.discontinued == discontinued)
        rows, total = paginate(session, Product, Product.product_id, filters, limit, offset)
        page = Page[ProductRead](
            items=[ProductRead.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
        return page.model_dump(mode="json")

    return cached_page(cache, "products", params, build)


@router.get("/{product_id}", response_model=ProductDetail)
def get_product(
    product_id: ProductId, response: Response, session: Session = Depends(get_session)
) -> Product:
    if product_id > SMALLINT_MAX:
        raise not_found("Producto", product_id)
    product = session.scalars(
        select(Product)
        .where(Product.product_id == product_id)
        .options(joinedload(Product.category), joinedload(Product.supplier))
    ).first()
    if product is None:
        raise not_found("Producto", product_id)
    set_etag(response, product.version)
    return product


@router.post(
    "", response_model=ProductRead, status_code=201, dependencies=[Depends(require_write_key)]
)
def create_product(
    body: ProductCreate,
    response: Response,
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
) -> Product:
    product = create_row(session, Product(**body.model_dump()))
    cache.invalidate("products")
    set_etag(response, product.version)
    return product


@router.patch(
    "/{product_id}", response_model=ProductRead, dependencies=[Depends(require_write_key)]
)
def update_product(
    product_id: ProductId,
    body: ProductUpdate,
    response: Response,
    expected_version: int = Depends(if_match_version),
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
) -> Product:
    product = update_row(
        session, Product, Product.product_id, product_id, expected_version, body.changes(), "Producto"
    )
    cache.invalidate("products")
    set_etag(response, product.version)
    return product
