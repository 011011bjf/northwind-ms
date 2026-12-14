"""Caché de listados en Redis. Falla en abierto: Redis nunca tumba el servicio."""

import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Lookup:
    """Resultado de consultar la caché.

    `key` es la clave de ESTA consulta, con la generación que se leyó al consultar; hay que usarla
    tal cual al guardar (`store`). `None` significa que la caché no se puede usar ahora.
    """

    key: str | None
    value: dict | None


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

    def lookup(self, resource: str, params: dict[str, Any]) -> Lookup:
        """Busca el listado y devuelve también la clave con la que hay que guardarlo.

        La generación se lee UNA sola vez. Si otro cliente escribe e invalida mientras este
        construye el listado desde la base de datos, el listado (posiblemente viejo) se guarda
        bajo la generación anterior, que ya nadie consulta, y no bajo la nueva.
        """
        if not self._usable():
            return Lookup(None, None)
        try:
            key = self._key(resource, params)
            raw = self._client.get(key)
            return Lookup(key, json.loads(raw) if raw else None)
        except (redis.RedisError, OSError, ValueError) as exc:
            self._trip()
            logger.warning("Caché no disponible al leer (%s); se usa la base de datos", type(exc).__name__)
            return Lookup(None, None)

    def get(self, resource: str, params: dict[str, Any]) -> dict | None:
        return self.lookup(resource, params).value

    def store(self, key: str | None, value: dict) -> None:
        """Guarda un listado bajo la clave que devolvió `lookup`; sin clave o sin caché, no hace nada."""
        if key is None or not self._usable():
            return
        try:
            self._client.set(key, json.dumps(value), ex=self._ttl)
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
