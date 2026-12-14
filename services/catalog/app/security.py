"""Clave de escritura compartida enviada en la cabecera X-API-Key (FR-010)."""

import hmac

from fastapi import Header, Request

from app.errors import AppError


def require_write_key(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    expected = request.app.state.settings.write_api_key.get_secret_value()
    if x_api_key is None or not hmac.compare_digest(
        x_api_key.encode("utf-8"), expected.encode("utf-8")
    ):
        raise AppError(
            status_code=401,
            code="unauthorized",
            message="Falta la clave de escritura o es inválida (cabecera X-API-Key).",
        )
