"""Comprueba SC-002, SC-006 y SC-009 de `web`, a través de `web` y contra los servicios reales.

SC-002: el 95 % de las pantallas de consulta responde en menos de 2 s.
SC-009: el diagnóstico responde en menos de 5 s.
SC-006: con --expect-down SERVICIO (parado antes a mano), la ruta de ese servicio falla con un
        mensaje claro en menos de 5 s, el diagnóstico lo marca y los demás servicios siguen.

Se ejecuta contra `web` ya desplegado y con los datos de Northwind cargados:

    python tests/performance/check_latency.py --base-url http://192.168.254.50:8003
    python tests/performance/check_latency.py --base-url ... --expect-down customers

Solo lee: no crea ni modifica datos. Solo usa la biblioteca estándar. Termina con código 1 si
algún umbral no se cumple.
"""

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

READ_THRESHOLD_SECONDS = 2.0
FAILURE_THRESHOLD_SECONDS = 5.0
DEFAULT_REQUESTS = 120
DEFAULT_CONCURRENCY = 4
SERVICE_PATHS = {"catalog": "/api/catalog/products?limit=20", "customers": "/api/customers/customers?limit=20", "orders": "/api/orders/orders?limit=20"}


def fetch(url: str, timeout: float = 15) -> tuple[int, float, bytes]:
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - dirección dada por quien lo ejecuta
            return response.status, time.perf_counter() - started, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, time.perf_counter() - started, exc.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, time.perf_counter() - started, b""


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, round(pct / 100 * len(ordered)) - 1))]


def screen_urls(base: str, count: int) -> list[str]:
    status, _, body = fetch(f"{base}/api/orders/orders?limit=100")
    ids = [item["order_id"] for item in json.loads(body)["items"]] if status == 200 else []
    urls = []
    for n in range(count):
        kind = n % 5
        if kind == 0:
            urls.append(f"{base}/api/catalog/products?limit=20&offset={(n % 3) * 20}")
        elif kind == 1:
            urls.append(f"{base}/api/customers/customers?limit=20&search=a")
        elif kind == 2:
            urls.append(f"{base}/api/orders/orders?limit=20&offset={(n % 4) * 20}")
        elif kind == 3 and ids:
            urls.append(f"{base}/api/orders/orders/{ids[n % len(ids)]}")
        else:
            urls.append(f"{base}/api/catalog/products/{1 + n % 20}")
    return urls


def check_reads(base: str, requests: int, concurrency: int) -> bool:
    urls = screen_urls(base, requests)
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(fetch, urls))
    durations = [d for _, d, _ in results]
    bad = sorted({s for s, _, _ in results if s not in (200, 404)})
    p95 = percentile(durations, 95)
    print(f"consultas: peticiones={len(results)} respuestas inesperadas={bad or 'ninguna'}")
    print(f"  p50={statistics.median(durations) * 1000:.0f} ms  p95={p95 * 1000:.0f} ms  umbral={READ_THRESHOLD_SECONDS * 1000:.0f} ms")
    return not bad and p95 < READ_THRESHOLD_SECONDS


def check_diagnostics(base: str, down: str | None) -> bool:
    status, elapsed, body = fetch(f"{base}/api/diagnostics")
    ok = status == 200 and elapsed < FAILURE_THRESHOLD_SECONDS
    print(f"diagnóstico: HTTP {status} en {elapsed * 1000:.0f} ms (umbral {FAILURE_THRESHOLD_SECONDS * 1000:.0f} ms)")
    if status != 200:
        return False
    services = {item["name"]: item for item in json.loads(body)["services"]}
    for name, item in services.items():
        expected_live = name != down
        print(f"  {name}: live={item['live']} ready={item['ready']} latencia={item['latency_ms']} ms")
        ok = ok and item["live"] == expected_live
    return ok


def check_down(base: str, down: str) -> bool:
    status, elapsed, body = fetch(base + SERVICE_PATHS[down])
    clear = b"service_unavailable" in body and b"127.0.0.1" not in body and b"Traceback" not in body
    print(f"servicio detenido ({down}): HTTP {status} en {elapsed * 1000:.0f} ms, mensaje claro={clear}")
    ok = status == 503 and elapsed < FAILURE_THRESHOLD_SECONDS and clear
    for name, path in SERVICE_PATHS.items():
        if name != down:
            other, _, _ = fetch(base + path)
            print(f"  {name} sigue funcionando: HTTP {other}")
            ok = ok and other == 200
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", required=True, help="dirección de web, p. ej. http://192.168.254.50:8003")
    parser.add_argument("--requests", type=int, default=DEFAULT_REQUESTS)
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("--expect-down", choices=sorted(SERVICE_PATHS), help="servicio detenido a propósito")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    results = [check_diagnostics(base, args.expect_down)]
    if args.expect_down:
        results.append(check_down(base, args.expect_down))
    else:
        results.append(check_reads(base, args.requests, args.concurrency))
    print("\nRESULTADO:", "TODO OK" if all(results) else "HAY FALLOS")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
