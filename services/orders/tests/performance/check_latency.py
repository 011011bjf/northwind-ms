"""Comprueba SC-002 y SC-003 de `orders`.

SC-002: el 95 % de las consultas de listado y detalle responde en menos de 1 s.
SC-003: con --creations N, el 95 % de las creaciones de pedido responde en menos de 2 s.

Se ejecuta contra el servicio ya desplegado y con los 830 pedidos cargados:

    python tests/performance/check_latency.py --base-url http://192.168.254.50:8002
    WRITE_API_KEY=... python tests/performance/check_latency.py --base-url ... --creations 20

La clave de escritura se lee de la variable de entorno WRITE_API_KEY, nunca de un argumento.
Cada creación deja un pedido de prueba en la base de datos (el servicio no permite borrarlo).
Solo usa la biblioteca estándar. Termina con código 1 si algún p95 supera su umbral o si hay
respuestas inesperadas.
"""

import argparse
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

DEFAULT_REQUESTS = 200
DEFAULT_THRESHOLD_SECONDS = 1.0
DEFAULT_CREATE_THRESHOLD_SECONDS = 2.0
DEFAULT_CONCURRENCY = 5
SAMPLE_PRODUCT_IDS = (3, 4, 6)  # productos activos del catálogo de Northwind (el 1 y el 2 están descontinuados)


def fetch(url: str, timeout: float, *, data: bytes | None = None, headers: dict | None = None) -> tuple[int, float, bytes]:
    started = time.perf_counter()
    request = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
            return response.status, time.perf_counter() - started, body
    except urllib.error.HTTPError as exc:
        return exc.code, time.perf_counter() - started, b""
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, time.perf_counter() - started, b""


def build_urls(base_url: str, count: int, timeout: float) -> list[str]:
    status, _, body = fetch(f"{base_url}/orders?limit=100", timeout)
    if status != 200:
        raise SystemExit(f"No se pudo leer los pedidos (HTTP {status}); ¿está desplegado y cargado?")
    ids = [item["order_id"] for item in json.loads(body)["items"]]
    if not ids:
        raise SystemExit("No hay pedidos: ejecute antes la carga inicial.")
    urls = []
    for n in range(count):
        if n % 2 == 0:
            urls.append(f"{base_url}/orders?limit={10 + (n % 5) * 10}&offset={(n % 4) * 10}")
        else:
            urls.append(f"{base_url}/orders/{ids[n % len(ids)]}")
    return urls


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round(pct / 100 * len(ordered)) - 1))
    return ordered[index]


def report(name: str, results: list[tuple[int, float, bytes]], threshold: float, ok_status: int) -> bool:
    durations = [duration for _, duration, _ in results]
    failures = [status for status, _, _ in results if status != ok_status]
    p95 = percentile(durations, 95)
    print(f"{name}: peticiones={len(results)} fallos={len(failures)}")
    print(
        f"  p50={statistics.median(durations) * 1000:.0f} ms  p95={p95 * 1000:.0f} ms  "
        f"máx={max(durations) * 1000:.0f} ms  umbral={threshold * 1000:.0f} ms"
    )
    if failures:
        print(f"  FALLO: respuestas distintas de {ok_status}: {sorted(set(failures))}")
        return False
    if p95 >= threshold:
        print(f"  FALLO: el p95 supera el umbral de {name}")
        return False
    print(f"  OK: {name} cumplido")
    return True


def create_orders(base_url: str, count: int, key: str, timeout: float) -> list[tuple[int, float, bytes]]:
    payload = json.dumps(
        {
            "customer_id": "ALFKI",
            "ship_name": "Prueba de latencia",
            "lines": [{"product_id": pid, "quantity": 1} for pid in SAMPLE_PRODUCT_IDS],
        }
    ).encode()
    headers = {"Content-Type": "application/json", "X-API-Key": key}
    return [fetch(f"{base_url}/orders", timeout, data=payload, headers=headers) for _ in range(count)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--requests", type=int, default=DEFAULT_REQUESTS)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD_SECONDS)
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("--creations", type=int, default=0, help="número de pedidos de prueba a crear (SC-003)")
    parser.add_argument("--create-threshold", type=float, default=DEFAULT_CREATE_THRESHOLD_SECONDS)
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    urls = build_urls(base_url, args.requests, timeout=args.threshold * 5)
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        results = list(pool.map(lambda u: fetch(u, args.threshold * 5), urls))
    ok = report("SC-002", results, args.threshold, 200)

    if args.creations:
        key = os.environ.get("WRITE_API_KEY")
        if not key:
            print("Defina la variable de entorno WRITE_API_KEY para medir las creaciones", file=sys.stderr)
            return 2
        created = create_orders(base_url, args.creations, key, args.create_threshold * 5)
        ok = report("SC-003", created, args.create_threshold, 201) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
