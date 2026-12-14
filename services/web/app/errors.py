"""Envoltura de error uniforme, igual a la de los servicios, y sus manejadores."""

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("web")

# Las respuestas 500 las genera un middleware externo al de cabeceras, así que las llevan aquí también.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, str]] | None = None,
        headers: dict[str, str] | None = None,
        service: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers
        self.service = service


def error_body(
    code: str, message: str, details: list[dict[str, str]] | None = None, service: str | None = None
) -> dict:
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = details
    if service:
        error["service"] = service
    return {"error": error}


def _response(status_code: int, body: dict, headers: dict[str, str] | None = None) -> JSONResponse:
    merged = {"Cache-Control": "no-store", **SECURITY_HEADERS, **(headers or {})}
    return JSONResponse(status_code=status_code, content=body, headers=merged)


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    body = error_body(exc.code, exc.message, exc.details, exc.service)
    return _response(exc.status_code, body, exc.headers)


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {"field": ".".join(str(part) for part in err["loc"][1:]) or str(err["loc"][0]), "message": str(err["msg"])}
        for err in exc.errors()
    ]
    return _response(422, error_body("validation_error", "Los datos enviados no son válidos.", details))


async def http_error_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    message = "El recurso solicitado no existe." if exc.status_code == 404 else "Operación no permitida."
    return _response(exc.status_code, error_body(code, message), getattr(exc, "headers", None))


async def unexpected_error_handler(_: Request, exc: Exception) -> JSONResponse:
    error_id = uuid.uuid4().hex
    logger.error("Error inesperado [%s]: %s", error_id, type(exc).__name__)
    return _response(
        500,
        error_body("internal_error", f"Error interno del servidor. Referencia para soporte: {error_id}."),
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
