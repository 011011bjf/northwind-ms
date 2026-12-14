from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: el proceso vive. No consulta a ningún servicio de datos."""
    return {"status": "ok"}
