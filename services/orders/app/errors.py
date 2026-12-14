"""Errores de dominio y manejadores que producen la envoltura de error uniforme."""

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import exc as sa_exc
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("orders")

DB_RETRY_AFTER_SECONDS = 5


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, str]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def dependency_unavailable(service: str) -> AppError:
    """503 cuando falla un servicio del que depende la creación; sin direcciones ni detalles."""
    return AppError(
        503,
        "dependency_unavailable",
        f"No se pudo validar con el servicio de {service} en este momento. "
        "No se guardó nada; intente de nuevo en unos segundos.",
        headers={"Retry-After": str(DB_RETRY_AFTER_SECONDS)},
    )


def error_body(code: str, message: str, details: list[dict[str, str]] | None = None) -> dict:
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {"error": error}


def _response(
    status_code: int, body: dict, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=body, headers=headers)


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return _response(exc.status_code, error_body(exc.code, exc.message, exc.details), exc.headers)


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(part) for part in err["loc"][1:]) or str(err["loc"][0]),
            "message": str(err["msg"]),
        }
        for err in exc.errors()
    ]
    return _response(
        422,
        error_body("validation_error", "Los datos enviados no son válidos.", details),
    )


async def http_error_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    message = "El recurso solicitado no existe." if exc.status_code == 404 else str(exc.detail)
    return _response(exc.status_code, error_body(code, message), getattr(exc, "headers", None))


async def database_unavailable_handler(_: Request, exc: Exception) -> JSONResponse:
    # El detalle técnico solo va al log; la respuesta es genérica.
    logger.error("PostgreSQL no disponible: %s", type(exc).__name__, exc_info=exc)
    return _response(
        503,
        error_body(
            "database_unavailable",
            "El servicio no puede acceder a la base de datos en este momento. "
            "Intente de nuevo en unos segundos.",
        ),
        {"Retry-After": str(DB_RETRY_AFTER_SECONDS)},
    )


async def data_error_handler(_: Request, exc: Exception) -> JSONResponse:
    # Un valor que PostgreSQL no admite (rango, formato): es un error del cliente, no del servidor.
    logger.warning("Valor rechazado por la base de datos: %s", type(getattr(exc, "orig", exc)).__name__)
    return _response(
        422,
        error_body("validation_error", "Uno de los valores enviados está fuera del rango permitido."),
    )


async def unexpected_error_handler(_: Request, exc: Exception) -> JSONResponse:
    error_id = uuid.uuid4().hex
    logger.error("Error inesperado [%s]", error_id, exc_info=exc)
    return _response(
        500,
        error_body(
            "internal_error",
            f"Error interno del servidor. Referencia para soporte: {error_id}.",
        ),
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    for db_error in (sa_exc.OperationalError, sa_exc.InterfaceError, sa_exc.TimeoutError):
        app.add_exception_handler(db_error, database_unavailable_handler)
    app.add_exception_handler(sa_exc.DataError, data_error_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
