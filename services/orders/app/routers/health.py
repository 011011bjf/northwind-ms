from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.cache import ListCache, get_cache
from app.db import get_session

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: indica que el proceso vive; no toca dependencias externas."""
    return {"status": "ok"}


@router.get("/health/ready")
def ready(
    session: Session = Depends(get_session), cache: ListCache = Depends(get_cache)
) -> dict[str, str]:
    """Readiness: PostgreSQL es imprescindible (503 si falla); Redis solo se informa."""
    session.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": "ok",
        "cache": "ok" if cache.is_available() else "degraded",
    }
