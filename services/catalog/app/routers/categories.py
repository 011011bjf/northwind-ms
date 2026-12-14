from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.orm import Session

from app.cache import ListCache, get_cache
from app.concurrency import if_match_version
from app.crud import cached_page, create_row, get_or_404, paginate, set_etag, update_row
from app.db import get_session
from app.models import Category
from app.schemas import CategoryCreate, CategoryRead, CategoryUpdate, Page
from app.security import require_write_key

router = APIRouter(prefix="/categories", tags=["categories"])

CategoryId = Annotated[int, Path(ge=1)]


@router.get("", response_model=Page[CategoryRead])
def list_categories(
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    def build() -> dict:
        rows, total = paginate(session, Category, Category.category_id, [], limit, offset)
        page = Page[CategoryRead](
            items=[CategoryRead.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
        )
        return page.model_dump(mode="json")

    return cached_page(cache, "categories", {"limit": limit, "offset": offset}, build)


@router.get("/{category_id}", response_model=CategoryRead)
def get_category(
    category_id: CategoryId, response: Response, session: Session = Depends(get_session)
) -> Category:
    category = get_or_404(session, Category, category_id, "Categoría")
    set_etag(response, category.version)
    return category


@router.post(
    "", response_model=CategoryRead, status_code=201, dependencies=[Depends(require_write_key)]
)
def create_category(
    body: CategoryCreate,
    response: Response,
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
) -> Category:
    category = create_row(session, Category(**body.model_dump()))
    cache.invalidate("categories")
    set_etag(response, category.version)
    return category


@router.patch(
    "/{category_id}", response_model=CategoryRead, dependencies=[Depends(require_write_key)]
)
def update_category(
    category_id: CategoryId,
    body: CategoryUpdate,
    response: Response,
    expected_version: int = Depends(if_match_version),
    session: Session = Depends(get_session),
    cache: ListCache = Depends(get_cache),
) -> Category:
    category = update_row(
        session, Category, Category.category_id, category_id, expected_version, body.changes(), "Categoría"
    )
    cache.invalidate("categories")
    set_etag(response, category.version)
    return category
