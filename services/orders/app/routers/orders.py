import datetime as dt

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.cache import ListCache, get_cache
from app.clients import Upstreams, get_upstreams
from app.crud import cached_page, create_order as save_order, get_order, list_orders
from app.db import get_session
from app.errors import AppError
from app.models import Order
from app.schemas import OrderCreate, OrderRead, OrderSummary, Page, normalize_customer_id, today
from app.security import require_write_key

router = APIRouter(prefix="/orders", tags=["orders"])

RESOURCE = "orders"


@router.get("", response_model=Page[OrderSummary])
def list_orders_endpoint(
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    customer_id: str | None = Query(None, pattern=r"^[A-Za-z0-9]{5}$"),
    date_from: dt.date | None = Query(None),
    date_to: dt.date | None = Query(None),
) -> dict:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppError(
            422,
            "validation_error",
            "Los datos enviados no son válidos.",
            [{"field": "date_from", "message": "date_from no puede ser posterior a date_to."}],
        )
    customer = normalize_customer_id(customer_id) if customer_id is not None else None
    params = {
        "limit": limit,
        "offset": offset,
        "customer_id": customer,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
    }

    def build() -> dict:
        filters = []
        if customer is not None:
            filters.append(Order.customer_id == customer)
        if date_from is not None:
            filters.append(Order.order_date >= date_from)
        if date_to is not None:
            filters.append(Order.order_date <= date_to)
        items, total = list_orders(session, filters, limit, offset)
        return Page[OrderSummary](items=items, total=total, limit=limit, offset=offset).model_dump(mode="json")

    return cached_page(cache, RESOURCE, params, build)


@router.get("/{order_id}", response_model=OrderRead)
def get_order_endpoint(
    order_id: int = Path(ge=1), session: Session = Depends(get_session)
) -> OrderRead:
    return get_order(session, order_id)


@router.post(
    "", response_model=OrderRead, status_code=201, dependencies=[Depends(require_write_key)]
)
def create_order_endpoint(
    body: OrderCreate,
    response: Response,
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
    upstreams: Upstreams = Depends(get_upstreams),
) -> OrderRead:
    # El cuerpo ya está validado: solo ahora se consulta a los otros servicios.
    # Un fallo de cualquiera de ellos es 503 y tiene prioridad sobre cualquier 422 (research.md §6).
    result = upstreams.validate(body.customer_id, [ln.product_id for ln in body.lines])

    details: list[dict[str, str]] = []
    if result.customer_id is None:
        details.append({"field": "customer_id", "message": "El cliente indicado no existe."})
    for index, line in enumerate(body.lines):
        product = result.products[line.product_id]
        field = f"lines.{index}.product_id"
        if product is None:
            details.append({"field": field, "message": "El producto indicado no existe."})
        elif product.discontinued:
            details.append({"field": field, "message": "El producto está descontinuado y no se puede pedir."})
    if details:
        raise AppError(422, "validation_error", "Los datos enviados no son válidos.", details)

    prices = {pid: info.unit_price for pid, info in result.products.items() if info is not None}
    order = save_order(session, body, result.customer_id, prices, today())
    cache.invalidate(RESOURCE)
    response.headers["Location"] = f"/orders/{order.order_id}"
    return order
