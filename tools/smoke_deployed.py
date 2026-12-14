"""Comprobación de humo de los tres servicios YA DESPLEGADOS. Solo lecturas: no crea ni modifica nada.

Úsala después de cada despliegue:

    python tools/smoke_deployed.py \\
        --catalog http://<host>:8000 --customers http://<host>:8001 --orders http://<host>:8002

Comprueba, por servicio: salud, datos cargados, que las respuestas reales cumplen su contrato
OpenAPI, errores esperados (404, 422), que las escrituras sin clave dan 401 y la latencia (p95);
y entre servicios, que los clientes y los productos de varios pedidos existen en `customers` y
`catalog`. Código de salida: 0 si todo pasa, 1 si algo falla.

Con `--web http://<host>:8003` comprueba además la interfaz (solo lecturas): su /health, las cuatro
páginas, que lo que reenvía coincide con el servicio y el diagnóstico de los tres servicios.

Necesita `pyyaml` y `jsonschema` (dependencias de desarrollo de cualquier servicio).
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "e2e"))
from common import Checker, call, contract_errors, percentile

MINIMUM = {"sample": {"catalog": 1, "customers": 1, "orders": 1}, "real": {"catalog": 77, "customers": 91, "orders": 830}}


def reachable(ck: Checker, name: str, base: str) -> bool:
    try:
        health = call(base, "GET", "/health", timeout=5)
        ready = call(base, "GET", "/health/ready", timeout=5)
    except OSError as error:
        ck.check(f"{name}: responde en {base}", False, type(error).__name__)
        return False
    ck.check(f"{name}: /health 200", health.status == 200 and health.body == {"status": "ok"})
    ck.check(
        f"{name}: /health/ready 200 con base de datos ok",
        ready.status == 200 and ready.body.get("database") == "ok",
        f"cache={ready.body.get('cache')}",
    )
    return health.status == 200


def check_service(ck: Checker, name: str, base: str, listing: str, page: str, detail: str, detail_schema: str, minimum: int, unknown: str, id_key: str) -> dict | None:
    r = call(base, "GET", f"{listing}?limit=100")
    ck.check(f"{name}: listado con al menos {minimum} elementos", r.status == 200 and r.body["total"] >= minimum, f"total={r.body['total'] if r.body else None}")
    errors = contract_errors(name, page, r.body)
    ck.check(f"{name}: el listado cumple el contrato ({page})", not errors, "; ".join(errors[:2]))
    first = r.body["items"][0]
    one = call(base, "GET", f"{detail}/{first[id_key]}")
    errors = contract_errors(name, detail_schema, one.body)
    ck.check(f"{name}: el detalle cumple el contrato ({detail_schema})", one.status == 200 and not errors, "; ".join(errors[:2]))
    ck.check(f"{name}: un identificador inexistente da 404", call(base, "GET", f"{detail}/{unknown}").status == 404)
    ck.check(f"{name}: un límite inválido da 422", call(base, "GET", f"{listing}?limit=0").status == 422)
    ck.check(f"{name}: crear sin X-API-Key da 401 (y no crea nada)", call(base, "POST", listing, {}).status == 401)
    times = [call(base, "GET", f"{listing}?limit={10 + n % 5 * 10}&offset={n % 4 * 10}").elapsed for n in range(30)]
    p95 = percentile(times, 95)
    ck.check(f"{name}: latencia p95 < 1 s en 30 listados", p95 < 1.0, f"p95={p95 * 1000:.0f} ms")
    return r.body


def check_web(ck: Checker, base: str, catalog: str) -> None:
    health = call(base, "GET", "/health", timeout=5)
    ck.check("web: /health 200", health.status == 200 and health.body == {"status": "ok"})
    for page in ("/catalog", "/customers", "/orders", "/config"):
        r = call(base, "GET", page, timeout=5)
        ck.check(f"web: la página {page} se sirve", r.status == 200 and "content-security-policy" in r.headers)
    direct = call(catalog, "GET", "/products?limit=5").body
    via = call(base, "GET", "/api/catalog/products?limit=5")
    ck.check("web: los productos por web coinciden con catalog", via.status == 200 and via.body == direct)
    ck.check("web: una ruta no permitida da 404 sin llegar al servicio", call(base, "GET", "/api/catalog/health").status == 404)
    diag = call(base, "GET", "/api/diagnostics", timeout=10)
    healthy = diag.status == 200 and all(s["live"] and s["ready"] for s in diag.body["services"])
    ck.check("web: el diagnóstico ve los tres servicios en marcha", healthy and len(diag.body["services"]) == 3, f"{diag.elapsed:.2f}s")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--customers", required=True)
    parser.add_argument("--orders", required=True)
    parser.add_argument("--web", help="dirección de la interfaz, p. ej. http://<host>:8003 (opcional)")
    parser.add_argument("--sample-data", action="store_true", help="no exigir el tamaño del dataset real (77/91/830)")
    args = parser.parse_args()
    urls = {"catalog": args.catalog.rstrip("/"), "customers": args.customers.rstrip("/"), "orders": args.orders.rstrip("/")}
    minimum = MINIMUM["sample" if args.sample_data else "real"]
    ck = Checker()

    reachability = [reachable(ck, name, base) for name, base in urls.items()]  # se comprueban todos
    if not all(reachability):
        return ck.summary()

    check_service(ck, "catalog", urls["catalog"], "/products", "ProductPage", "/products", "ProductDetail", minimum["catalog"], "99999", "product_id")
    check_service(ck, "customers", urls["customers"], "/customers", "CustomerPage", "/customers", "Customer", minimum["customers"], "ZZZZZ", "customer_id")
    orders = check_service(ck, "orders", urls["orders"], "/orders", "OrderPage", "/orders", "Order", minimum["orders"], "99999999999", "order_id")

    # Entre servicios: los clientes y los productos de los pedidos existen en customers y catalog
    missing_customers, missing_products = [], []
    for summary in orders["items"][:5]:
        order = call(urls["orders"], "GET", f"/orders/{summary['order_id']}").body
        if call(urls["customers"], "GET", f"/customers/{order['customer_id']}").status != 200:
            missing_customers.append(order["customer_id"])
        missing_products += [ln["product_id"] for ln in order["lines"] if call(urls["catalog"], "GET", f"/products/{ln['product_id']}").status != 200]
    ck.check("entre servicios: los clientes de 5 pedidos existen en customers", not missing_customers, str(missing_customers))
    ck.check("entre servicios: los productos de 5 pedidos existen en catalog", not missing_products, str(missing_products))
    if args.web:
        check_web(ck, args.web.rstrip("/"), urls["catalog"])
    return ck.summary()


if __name__ == "__main__":
    sys.exit(main())
