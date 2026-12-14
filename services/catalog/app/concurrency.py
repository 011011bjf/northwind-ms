"""ETag e If-Match a partir del campo `version` (FR-011)."""

from fastapi import Header

from app.errors import AppError


def etag_for(version: int) -> str:
    return f'"{version}"'


def parse_if_match(value: str | None) -> int:
    if value is None or not value.strip():
        raise AppError(
            status_code=428,
            code="precondition_required",
            message="Falta la cabecera If-Match con el ETag del recurso que se quiere modificar.",
        )
    token = value.strip()
    if token.startswith("W/"):
        token = token[2:]
    token = token.strip('"')
    if not token.isdigit():
        raise version_mismatch()
    return int(token)


def version_mismatch() -> AppError:
    return AppError(
        status_code=412,
        code="version_mismatch",
        message=(
            "El recurso cambió desde que se consultó o la versión indicada no es válida. "
            "Vuelva a consultarlo y reintente con el nuevo ETag."
        ),
    )


def if_match_version(if_match: str | None = Header(default=None)) -> int:
    """Dependencia de FastAPI: versión esperada por el solicitante."""
    return parse_if_match(if_match)
