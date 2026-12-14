from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from app.allowlist import resolve
from app.diagnostics import diagnostics
from app.errors import AppError
from app.proxy import forward

router = APIRouter(prefix="/api", tags=["api"])

ALL_METHODS = ["GET", "POST", "PATCH", "PUT", "DELETE", "HEAD", "OPTIONS"]


@router.get("/diagnostics")
async def get_diagnostics(request: Request) -> JSONResponse:
    result = await diagnostics(request.app.state.client, request.app.state.settings)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.api_route("/{service}/{path:path}", methods=ALL_METHODS, include_in_schema=False)
async def proxy(service: str, path: str, request: Request) -> Response:
    resolution = resolve(service, request.method, "/" + path)
    if resolution.status == "not_found":
        raise AppError(404, "not_found", "El recurso solicitado no existe.")
    if resolution.status == "method_not_allowed":
        raise AppError(
            405, "method_not_allowed", "Operación no permitida.", headers={"Allow": ", ".join(resolution.allowed)}
        )
    return await forward(request, service, "/" + path)
