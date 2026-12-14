"""Utilidades compartidas por las pruebas de punta a punta y de humo (solo HTTP, sin dependencias propias)."""

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPECS = {
    "catalog": ROOT / "specs" / "001-product-catalog" / "contracts" / "openapi.yaml",
    "customers": ROOT / "specs" / "002-customers" / "contracts" / "openapi.yaml",
    "orders": ROOT / "specs" / "003-orders" / "contracts" / "openapi.yaml",
}


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict[str, str]
    body: object
    elapsed: float

    def header(self, name: str) -> str | None:
        return self.headers.get(name.lower())


def call(base: str, method: str, path: str, body: object = None, headers: dict | None = None, timeout: float = 10) -> Response:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        base + path, method=method, data=data, headers={"Content-Type": "application/json", **(headers or {})}
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, raw, head = response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        status, raw, head = error.code, error.read(), error.headers
    is_json = "json" in (head.get("content-type") or "")
    parsed = (json.loads(raw) if is_json else raw.decode("utf-8", "replace")) if raw else None
    return Response(status, {k.lower(): v for k, v in head.items()}, parsed, time.perf_counter() - started)


class Checker:
    """Registra comprobaciones, las imprime y resume el resultado."""

    def __init__(self) -> None:
        self.passed = 0
        self.failed: list[str] = []

    def check(self, name: str, condition: bool, detail: str = "") -> bool:
        print(("PASS " if condition else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if condition:
            self.passed += 1
        else:
            self.failed.append(name)
        return condition

    def summary(self) -> int:
        total = self.passed + len(self.failed)
        print(f"\nRESULTADO: {'TODO OK' if not self.failed else 'HAY FALLOS'} ({self.passed}/{total})")
        for name in self.failed:
            print("  - falló:", name)
        return 0 if not self.failed else 1


@lru_cache
def _spec(service: str) -> dict:
    import yaml  # dependencia de desarrollo de los servicios

    return yaml.safe_load(SPECS[service].read_text(encoding="utf-8"))


def contract_errors(service: str, schema_name: str, instance: object) -> list[str]:
    """Errores de `instance` frente al esquema `schema_name` del contrato OpenAPI del servicio."""
    from jsonschema import Draft202012Validator

    schema = {"$ref": f"#/components/schemas/{schema_name}", "components": _spec(service)["components"]}
    return [e.message for e in Draft202012Validator(schema).iter_errors(instance)]


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, round(pct / 100 * len(ordered)) - 1))]
