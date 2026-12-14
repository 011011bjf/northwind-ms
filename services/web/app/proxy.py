"""Reenvío de las llamadas del navegador a los servicios, con la clave de escritura añadida aquí."""

import asyncio
import logging

import httpx
from fastapi import Request, Response

from app.config import DISPLAY_NAMES, Settings
from app.errors import AppError

logger = logging.getLogger("web.proxy")

WRITE_METHODS = frozenset({"POST", "PATCH"})
MAX_QUERY_LENGTH = 2048


def unavailable(service: str) -> AppError:
    return AppError(
        503,
        "service_unavailable",
        f"El servicio de {DISPLAY_NAMES[service]} no responde en este momento. Inténtelo de nuevo en unos segundos.",
        headers={"Retry-After": "5"},
        service=service,
    )


async def read_body(request: Request, limit: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise _too_large()
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise _too_large()
        chunks.append(chunk)
    return b"".join(chunks)


def _too_large() -> AppError:
    return AppError(413, "payload_too_large", "El cuerpo de la petición es demasiado grande.")


def _check_json(request: Request) -> None:
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type != "application/json":
        raise AppError(415, "unsupported_media_type", "Las escrituras deben enviarse como application/json.")


def upstream_headers(request: Request, settings: Settings, service: str, write: bool) -> dict[str, str]:
    """Solo pasan Accept, Content-Type e If-Match; la clave la pone este servidor, nunca el navegador."""
    headers = {"Accept": "application/json"}
    if write:
        headers["Content-Type"] = "application/json"
        headers["X-API-Key"] = settings.write_key(service)
    if if_match := request.headers.get("if-match"):
        headers["If-Match"] = if_match
    return headers


def public_location(service: str, location: str | None) -> str | None:
    if location and location.startswith("/") and not location.startswith("//"):
        return f"/api/{service}{location}"
    return None


def build_response(service: str, upstream: httpx.Response) -> Response:
    media_type = upstream.headers.get("content-type", "").split(";")[0].strip().lower()
    if upstream.content and media_type != "application/json":
        # Un cuerpo que no es JSON no viene de nuestro servicio (balanceador, página de error): se oculta.
        raise unavailable(service)
    headers = {"Cache-Control": "no-store"}
    if etag := upstream.headers.get("etag"):
        headers["ETag"] = etag
    if location := public_location(service, upstream.headers.get("location")):
        headers["Location"] = location
    if retry_after := upstream.headers.get("retry-after"):
        headers["Retry-After"] = retry_after
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type="application/json" if upstream.content else None,
        headers=headers,
    )


async def forward(request: Request, service: str, path: str) -> Response:
    settings: Settings = request.app.state.settings
    client: httpx.AsyncClient = request.app.state.client
    method = request.method.upper()
    write = method in WRITE_METHODS
    body = None
    if write:
        _check_json(request)
        body = await read_body(request, settings.max_body_bytes)
    query = request.url.query
    if len(query) > MAX_QUERY_LENGTH:
        raise AppError(414, "uri_too_long", "La consulta es demasiado larga.")
    url = settings.base_url(service) + path + (f"?{query}" if query else "")
    try:
        async with asyncio.timeout(settings.upstream_timeout_seconds):
            upstream = await client.request(
                method, url, content=body, headers=upstream_headers(request, settings, service, write)
            )
    except (httpx.HTTPError, TimeoutError) as exc:
        # Solo el tipo de fallo al registro: nunca la dirección ni las cabeceras.
        logger.warning("Fallo al llamar a %s: %s", service, type(exc).__name__)
        raise unavailable(service) from exc
    return build_response(service, upstream)
