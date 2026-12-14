"""Caché de listados en Redis. Falla en abierto: Redis nunca tumba el servicio."""

import hashlib
import json
import logging
import time
from collections.abc import Callable
from typing import Any

import redis
from fastapi import Request

logger = logging.getLogger("customers.cache")

_PREFIX = "customers"

# Tras un fallo de Redis no se vuelve a intentar durante este tiempo: así solo la primera
# petición espera el timeout y las demás se sirven directo desde la base de datos.
DEFAULT_COOLDOWN_SECONDS = 10.0


def build_redis_client(url: str, timeout_seconds: float) -> redis.Redis:
    return redis.Redis.from_url(
        url,
        socket_connect_timeout=timeout_seconds,
        socket_timeout=timeout_seconds,
        decode_responses=True,
    )


class ListCache:
    def __init__(
        self,
        client: redis.Redis | None,
        ttl_seconds: int,
        cooldown_seconds: float = DEFAULT_COOLDOWN_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._ttl = ttl_seconds
        self._cooldown = cooldown_seconds
        self._clock = clock
        self._retry_at = 0.0

    def _usable(self) -> bool:
        """Hay cliente y no estamos dentro del enfriamiento posterior a un fallo."""
        return self._client is not None and self._clock() >= self._retry_at

    def _trip(self) -> None:
        self._retry_at = self._clock() + self._cooldown

    def _generation(self, resource: str) -> int:
        assert self._client is not None
        raw = self._client.get(f"{_PREFIX}:gen:{resource}")
        return int(raw) if raw else 0

    def _key(self, resource: str, params: dict[str, Any]) -> str:
        digest = hashlib.sha256(
            json.dumps(params, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()[:32]
        return f"{_PREFIX}:list:{resource}:g{self._generation(resource)}:{digest}"

    def get(self, resource: str, params: dict[str, Any]) -> dict | None:
        if not self._usable():
            return None
        try:
            raw = self._client.get(self._key(resource, params))
            return json.loads(raw) if raw else None
        except (redis.RedisError, OSError, ValueError) as exc:
            self._trip()
            logger.warning("Caché no disponible al leer (%s); se usa la base de datos", type(exc).__name__)
            return None

    def set(self, resource: str, params: dict[str, Any], value: dict) -> None:
        if not self._usable():
            return
        try:
            self._client.set(self._key(resource, params), json.dumps(value), ex=self._ttl)
        except (redis.RedisError, OSError, ValueError) as exc:
            self._trip()
            logger.warning("Caché no disponible al escribir (%s)", type(exc).__name__)

    def invalidate(self, resource: str) -> None:
        """Invalida todos los listados del recurso; un fallo no afecta a la escritura."""
        if not self._usable():
            return
        try:
            self._client.incr(f"{_PREFIX}:gen:{resource}")
        except (redis.RedisError, OSError) as exc:
            self._trip()
            logger.warning(
                "No se pudo invalidar la caché de %s (%s); los listados pueden estar "
                "desactualizados hasta el TTL",
                resource,
                type(exc).__name__,
            )

    def is_available(self) -> bool:
        """Comprueba Redis de verdad (aunque haya enfriamiento) y actualiza el estado del corte."""
        if self._client is None:
            return False
        try:
            available = bool(self._client.ping())
        except (redis.RedisError, OSError):
            available = False
        if available:
            self._retry_at = 0.0
        else:
            self._trip()
        return available


def get_cache(request: Request) -> ListCache:
    return request.app.state.cache
