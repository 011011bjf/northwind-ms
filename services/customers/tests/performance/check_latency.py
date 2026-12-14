"""Comprueba SC-002: el 95 % de las consultas de listado y detalle responde en menos de 1 s.

Se ejecuta contra el servicio ya desplegado y con los 91 clientes cargados:

    python tests/performance/check_latency.py --base-url http://192.168.254.50:8001

Solo usa la biblioteca estándar. Termina con código 1 si el p95 supera el umbral o si hay
respuestas distintas de 200.
"""

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

DEFAULT_REQUESTS = 200
DEFAULT_THRESHOLD_SECONDS = 1.0
DEFAULT_CONCURRENCY = 5


def fetch(url: str, timeout: float) -> tuple[int, float, bytes]:
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = response.read()
            return response.status, time.perf_counter() - started, body
    except urllib.error.HTTPError as exc:
        return exc.code, time.perf_counter() - started, b""
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, time.perf_counter() - started, b""


def build_urls(base_url: str, count: int, timeout: float) -> list[str]:
    status, _, body = fetch(f"{base_url}/customers?limit=100", timeout)
    if status != 200:
        raise SystemExit(f"No se pudo leer los clientes (HTTP {status}); ¿está desplegado y cargado?")
    ids = [item["customer_id"] for item in json.loads(body)["items"]]
    if not ids:
        raise SystemExit("La cartera de clientes está vacía: ejecute antes la carga inicial.")
    urls = []
    for n in range(count):
        if n % 2 == 0:
            urls.append(f"{base_url}/customers?limit={10 + (n % 5) * 10}&offset={(n % 4) * 10}")
        else:
            urls.append(f"{base_url}/customers/{ids[n % len(ids)]}")
    return urls


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round(pct / 100 * len(ordered)) - 1))
    return ordered[index]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--requests", type=int, default=DEFAULT_REQUESTS)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD_SECONDS)
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    urls = build_urls(base_url, args.requests, timeout=args.threshold * 5)
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        results = list(pool.map(lambda u: fetch(u, args.threshold * 5), urls))

    durations = [duration for _, duration, _ in results]
    failures = [status for status, _, _ in results if status != 200]
    p95 = percentile(durations, 95)
    print(f"Peticiones: {len(results)}  fallos: {len(failures)}")
    print(
        f"p50={statistics.median(durations) * 1000:.0f} ms  p95={p95 * 1000:.0f} ms  "
        f"máx={max(durations) * 1000:.0f} ms  umbral={args.threshold * 1000:.0f} ms"
    )
    if failures:
        print(f"FALLO: respuestas distintas de 200: {sorted(set(failures))}")
        return 1
    if p95 >= args.threshold:
        print("FALLO: el p95 supera el umbral de SC-002")
        return 1
    print("OK: SC-002 cumplido")
    return 0


if __name__ == "__main__":
    sys.exit(main())
