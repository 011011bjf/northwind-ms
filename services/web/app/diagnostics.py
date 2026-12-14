"""Estado de los tres servicios para la página de Configuración."""

import asyncio
import time

import httpx

from app.config import SERVICE_NAMES, Settings

CHECK_KEYS = ("database", "cache")


async def _get(client: httpx.AsyncClient, url: str, timeout: float) -> tuple[httpx.Response | None, int | None]:
    started = time.perf_counter()
    try:
        async with asyncio.timeout(timeout):
            response = await client.get(url, headers={"Accept": "application/json"})
    except (httpx.HTTPError, TimeoutError):
        return None, None
    return response, round((time.perf_counter() - started) * 1000)


def _checks(response: httpx.Response | None) -> dict[str, str]:
    if response is None or response.status_code != 200:
        return {}
    try:
        data = response.json()
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: data[key] for key in CHECK_KEYS if isinstance(data.get(key), str) and len(data[key]) <= 20}


async def check_service(client: httpx.AsyncClient, settings: Settings, name: str) -> dict:
    base = settings.base_url(name)
    timeout = settings.upstream_timeout_seconds
    (live_response, latency), (ready_response, _) = await asyncio.gather(
        _get(client, f"{base}/health", timeout), _get(client, f"{base}/health/ready", timeout)
    )
    live = live_response is not None and live_response.status_code == 200
    ready = live and ready_response is not None and ready_response.status_code == 200
    return {
        "name": name,
        "public_url": settings.public_url(name),
        "live": live,
        "ready": ready,
        "latency_ms": latency if live else None,
        "checks": _checks(ready_response) if ready else {},
    }


async def diagnostics(client: httpx.AsyncClient, settings: Settings) -> dict:
    results = await asyncio.gather(*(check_service(client, settings, name) for name in SERVICE_NAMES))
    return {"services": list(results)}
