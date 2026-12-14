from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.cache import ListCache, get_cache
from app.concurrency import if_match_version
from app.crud import (
    cached_page,
    create_row,
    escape_like,
    get_or_404,
    paginate,
    set_etag,
    update_row,
)
from app.db import get_session
from app.models import Customer
from app.schemas import CustomerCreate, CustomerRead, CustomerUpdate, Page
from app.security import require_write_key

router = APIRouter(prefix="/customers", tags=["customers"])

RESOURCE = "customers"


@router.get("", response_model=Page[CustomerRead])
def list_customers(
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    country: str | None = Query(None, max_length=15),
    city: str | None = Query(None, max_length=15),
    search: str | None = Query(None, max_length=40),
) -> dict:
    search = (search or "").strip() or None
    params = {"limit": limit, "offset": offset, "country": country, "city": city, "search": search}

    def build() -> dict:
        filters = []
        if country is not None:
            filters.append(func.lower(Customer.country) == country.lower())
        if city is not None:
            filters.append(func.lower(Customer.city) == city.lower())
        if search is not None:
            filters.append(Customer.company_name.ilike(f"%{escape_like(search)}%", escape="\\"))
        rows, total = paginate(session, filters, limit, offset)
        page = Page[CustomerRead](
            items=[CustomerRead.model_validate(r) for r in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
        return page.model_dump(mode="json")

    return cached_page(cache, RESOURCE, params, build)


@router.get("/{customer_id}", response_model=CustomerRead)
def get_customer(
    customer_id: str, response: Response, session: Session = Depends(get_session)
) -> Customer:
    customer = get_or_404(session, customer_id)
    set_etag(response, customer.version)
    return customer


@router.post(
    "", response_model=CustomerRead, status_code=201, dependencies=[Depends(require_write_key)]
)
def create_customer(
    body: CustomerCreate,
    response: Response,
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
) -> Customer:
    customer = create_row(session, Customer(**body.model_dump()))
    cache.invalidate(RESOURCE)
    set_etag(response, customer.version)
    return customer


@router.patch(
    "/{customer_id}", response_model=CustomerRead, dependencies=[Depends(require_write_key)]
)
def update_customer(
    customer_id: str,
    body: CustomerUpdate,
    response: Response,
    expected_version: int = Depends(if_match_version),
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
) -> Customer:
    customer = update_row(session, customer_id, expected_version, body.changes())
    cache.invalidate(RESOURCE)
    set_etag(response, customer.version)
    return customer
