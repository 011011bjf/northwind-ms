"""Clave de escritura compartida enviada en la cabecera X-API-Key (FR-007)."""

import hmac

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from app.errors import AppError, error_body

# Cualquier método que pueda modificar datos exige la clave, exista o no la ruta.
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

_UNAUTHORIZED_MESSAGE = "Falta la clave de escritura o es inválida (cabecera X-API-Key)."


def _key_is_valid(provided: str | None, expected: str) -> bool:
    return provided is not None and hmac.compare_digest(
        provided.encode("utf-8"), expected.encode("utf-8")
    )


def require_write_key(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    expected = request.app.state.settings.write_api_key.get_secret_value()
    if not _key_is_valid(x_api_key, expected):
        raise AppError(status_code=401, code="unauthorized", message=_UNAUTHORIZED_MESSAGE)


def install_write_key_guard(app: FastAPI) -> None:
    """Rechaza con 401 las escrituras sin clave válida ANTES de leer el cuerpo.

    FastAPI valida el cuerpo antes de resolver las dependencias, así que un JSON malformado sin
    clave daría 422 y revelaría cómo se validan los datos a quien no está autorizado.
    `require_write_key` se mantiene en cada ruta como segunda barrera.
    """

    @app.middleware("http")
    async def reject_unauthorized_writes(request: Request, call_next):
        if request.method in WRITE_METHODS:
            expected = app.state.settings.write_api_key.get_secret_value()
            if not _key_is_valid(request.headers.get("x-api-key"), expected):
                return JSONResponse(
                    status_code=401, content=error_body("unauthorized", _UNAUTHORIZED_MESSAGE)
                )
        return await call_next(request)
