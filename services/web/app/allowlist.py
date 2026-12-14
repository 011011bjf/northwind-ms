"""Lista cerrada de operaciones que `web` reenvía a los servicios (contracts/routes.yaml)."""

import re
from dataclasses import dataclass, field

_ID = r"[0-9]{1,10}"
_CUSTOMER_ID = r"[A-Za-z0-9]{5}"


@dataclass(frozen=True)
class Route:
    method: str
    template: str
    pattern: re.Pattern[str]


def _route(method: str, template: str) -> Route:
    regex = template.replace("{customer_id}", _CUSTOMER_ID).replace("{id}", _ID)
    return Route(method, template, re.compile(regex, re.ASCII))


def _crud(base: str, id_name: str = "{id}") -> list[Route]:
    return [
        _route("GET", base),
        _route("GET", f"{base}/{id_name}"),
        _route("POST", base),
        _route("PATCH", f"{base}/{id_name}"),
    ]


ALLOWED: dict[str, list[Route]] = {
    "catalog": [*_crud("/products"), *_crud("/categories"), *_crud("/suppliers")],
    "customers": _crud("/customers", "{customer_id}"),
    "orders": [_route("GET", "/orders"), _route("GET", "/orders/{id}"), _route("POST", "/orders")],
}


@dataclass(frozen=True)
class Resolution:
    status: str  # "ok" | "not_found" | "method_not_allowed"
    allowed: tuple[str, ...] = field(default_factory=tuple)


def resolve(service: str, method: str, path: str) -> Resolution:
    routes = ALLOWED.get(service)
    if routes is None:
        return Resolution("not_found")
    methods = [route.method for route in routes if route.pattern.fullmatch(path)]
    if not methods:
        return Resolution("not_found")
    if method.upper() in methods:
        return Resolution("ok", tuple(methods))
    return Resolution("method_not_allowed", tuple(methods))
