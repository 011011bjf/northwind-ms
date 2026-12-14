"""Prueba de punta a punta de los tres servicios, en local y sin infraestructura externa.

Levanta PostgreSQL embebido (pgserver), un servidor Redis simulado (fakeredis) y los tres servicios
REALES (`catalog`, `customers` y `orders`) como procesos uvicorn, aplica las migraciones, carga los
datos y recorre los escenarios que cruzan servicios: creación de pedidos con precio copiado,
rechazos por cliente o producto inexistente o descontinuado, instantánea de precios, caída de
`customers`, `catalog` y Redis, y validación de las respuestas reales contra los contratos OpenAPI.

Uso (desde la raíz; necesita las dependencias de desarrollo de un servicio, p. ej. las de orders):

    python tools/e2e/run_e2e.py                              # con los datos de muestra de los tests
    python tools/e2e/run_e2e.py --northwind-sql RUTA.sql     # con el northwind.sql real (77/91/830)

No toca ninguna infraestructura real. Código de salida: 0 si todo pasa, 1 si algo falla.
"""

import argparse
import datetime as dt
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, Checker, call, contract_errors
from web_scenarios import web_scenarios

KEY = "e2e-write-key"
WRITE = {"X-API-Key": KEY}
SERVICES = ("catalog", "customers", "orders")
EXPECTED = {"sample": {"products": 6, "customers": 4, "orders": 3}, "real": {"products": 77, "customers": 91, "orders": 830}}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Service:
    def __init__(self, name: str, port: int, env: dict[str, str], logs: Path) -> None:
        self.name, self.port, self.env = name, port, env
        self.dir = ROOT / "services" / name
        self.log = logs / f"{name}.log"
        self.process: subprocess.Popen | None = None

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def run(self, *args: str) -> None:
        result = subprocess.run([sys.executable, *args], cwd=self.dir, env=self.env, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise SystemExit(f"{self.name}: falló `{' '.join(args)}`:\n{result.stdout}\n{result.stderr}")

    def start(self) -> None:
        handle = open(self.log, "a", encoding="utf-8")  # noqa: SIM115 - vive lo que vive el proceso
        self.process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory", "--port", str(self.port)],
            cwd=self.dir, env=self.env, stdout=handle, stderr=subprocess.STDOUT,
        )
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                urllib.request.urlopen(self.base + "/health", timeout=1)
                return
            except OSError:
                time.sleep(0.3)
        raise SystemExit(f"{self.name} no arrancó; mira {self.log}")

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.process = None


class TcpProxy:
    """Proxy TCP delante de Redis: `cut()` lo «apaga» de verdad, cerrando también las conexiones ya abiertas."""

    def __init__(self, target_port: int) -> None:
        self.target = target_port
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self.sockets: list[socket.socket] = []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            try:
                client, _ = self.listener.accept()
                upstream = socket.create_connection(("127.0.0.1", self.target))
            except OSError:
                return
            self.sockets += [client, upstream]
            for source, sink in ((client, upstream), (upstream, client)):
                threading.Thread(target=self._pipe, args=(source, sink), daemon=True).start()

    @staticmethod
    def _pipe(source: socket.socket, sink: socket.socket) -> None:
        try:
            while data := source.recv(65536):
                sink.sendall(data)
        except OSError:
            pass
        finally:
            for sock in (source, sink):
                try:
                    sock.close()
                except OSError:
                    pass

    def cut(self) -> None:
        self.listener.close()
        for sock in self.sockets:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()


def money(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def line_amount(price: float, quantity: int, discount: float) -> Decimal:
    return (money(price) * quantity * (1 - Decimal(str(discount)))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def scenarios(ck: Checker, svc: dict[str, Service], redis_proxy: TcpProxy, expected: dict[str, int], real: bool) -> None:
    cat, cus, ord_ = svc["catalog"].base, svc["customers"].base, svc["orders"].base

    # 1. Datos cargados y salud
    for name, path, key in (("catalog", "/products?limit=1", "products"), ("customers", "/customers?limit=1", "customers"), ("orders", "/orders?limit=1", "orders")):
        r = call(svc[name].base, "GET", path)
        ck.check(f"datos: {key} cargados", r.status == 200 and r.body["total"] == expected[key], f"total={r.body['total'] if r.body else None}, esperado={expected[key]}")
    for name in SERVICES:
        r = call(svc[name].base, "GET", "/health/ready")
        ck.check(f"salud: {name} /health/ready", r.status == 200 and r.body == {"status": "ok", "database": "ok", "cache": "ok"}, str(r.body))

    # 2. Datos de trabajo, tomados de los propios servicios
    active = call(cat, "GET", "/products?discontinued=false&limit=100").body["items"]
    prod_a, prod_b = active[0], active[1]
    discontinued = call(cat, "GET", "/products?discontinued=true&limit=1").body["items"][0]["product_id"]
    customer_id = call(cus, "GET", "/customers?limit=1").body["items"][0]["customer_id"]
    orders_before = call(ord_, "GET", "/orders?limit=1").body["total"]

    # 3. Contratos: las respuestas REALES cumplen los OpenAPI
    for service, schema, path in (("catalog", "ProductDetail", f"/products/{prod_a['product_id']}"), ("customers", "Customer", f"/customers/{customer_id}")):
        r = call(svc[service].base, "GET", path)
        errors = contract_errors(service, schema, r.body)
        ck.check(f"contrato: {service} {path} cumple {schema}", r.status == 200 and not errors, "; ".join(errors[:2]))

    # 4. Alta de pedido: el cliente y los productos se validan contra los otros servicios y el precio se copia
    body = {"customer_id": customer_id.lower(), "lines": [
        {"product_id": prod_a["product_id"], "quantity": 2},
        {"product_id": prod_b["product_id"], "quantity": 1, "discount": 0.1},
    ]}
    before = dt.datetime.now(dt.UTC).date()
    created = call(ord_, "POST", "/orders", body, WRITE)
    after = dt.datetime.now(dt.UTC).date()
    order = created.body
    ck.check("pedido: sin X-API-Key da 401", call(ord_, "POST", "/orders", body).status == 401)
    ok = created.status == 201 and order["customer_id"] == customer_id and created.header("location") == f"/orders/{order['order_id']}"
    ck.check("pedido: 201 con Location y cliente canónico", ok, f"status={created.status}")
    prices = {ln["product_id"]: ln["unit_price"] for ln in order["lines"]}
    ck.check("pedido: el precio de cada línea es el vigente en catalog", prices == {prod_a["product_id"]: prod_a["unit_price"], prod_b["product_id"]: prod_b["unit_price"]})
    expected_total = line_amount(prod_a["unit_price"], 2, 0) + line_amount(prod_b["unit_price"], 1, 0.1)
    ck.check("pedido: total correcto y fecha de hoy", money(order["total_amount"]) == expected_total and order["order_date"] in {before.isoformat(), after.isoformat()}, f"total={order['total_amount']} esperado={expected_total}")
    errors = contract_errors("orders", "Order", order)
    ck.check("contrato: el pedido creado cumple Order", not errors, "; ".join(errors[:2]))
    again = call(ord_, "GET", f"/orders/{order['order_id']}")
    listing = call(ord_, "GET", f"/orders?customer_id={customer_id}&limit=100")
    ck.check("pedido: consulta y listado reflejan el alta", again.body == order and any(i["order_id"] == order["order_id"] for i in listing.body["items"]))

    # 5. Rechazos: nada se guarda
    for name, payload, field in (
        ("cliente inexistente", {**body, "customer_id": "ZZZZZ"}, "customer_id"),
        ("producto inexistente", {"customer_id": customer_id, "lines": [{"product_id": 32000, "quantity": 1}]}, "lines.0.product_id"),
        ("producto descontinuado", {"customer_id": customer_id, "lines": [{"product_id": discontinued, "quantity": 1}]}, "lines.0.product_id"),
        ("precio enviado por el cliente", {"customer_id": customer_id, "lines": [{"product_id": prod_a["product_id"], "quantity": 1, "unit_price": 0.01}]}, "lines.0.unit_price"),
    ):
        r = call(ord_, "POST", "/orders", payload, WRITE)
        ck.check(f"rechazo: {name} da 422 en {field}", r.status == 422 and field in {d["field"] for d in r.body["error"]["details"]}, f"status={r.status}")
    ck.check("rechazo: no se guardó ningún pedido", call(ord_, "GET", "/orders?limit=1").body["total"] == orders_before + 1)

    # 6. Instantánea de precios: cambiar catalog no altera pedidos existentes; los nuevos usan el precio nuevo
    product = call(cat, "GET", f"/products/{prod_a['product_id']}")
    new_price = float(money(prod_a["unit_price"] + 1))
    patched = call(cat, "PATCH", f"/products/{prod_a['product_id']}", {"unit_price": new_price}, {**WRITE, "If-Match": product.header("etag")})
    ck.check("catalog: PATCH de precio con If-Match", patched.status == 200 and patched.body["unit_price"] == new_price)
    old = call(ord_, "GET", f"/orders/{order['order_id']}").body
    ck.check("instantánea: el pedido existente conserva su precio", old["lines"][0]["unit_price"] == prod_a["unit_price"])
    second = call(ord_, "POST", "/orders", {"customer_id": customer_id, "lines": [{"product_id": prod_a["product_id"], "quantity": 1}]}, WRITE)
    ck.check("instantánea: un pedido nuevo usa el precio nuevo", second.status == 201 and second.body["lines"][0]["unit_price"] == new_price)
    stale = call(cat, "PATCH", f"/products/{prod_a['product_id']}", {"unit_price": 1}, {**WRITE, "If-Match": product.header("etag")})
    ck.check("catalog: un If-Match desactualizado da 412", stale.status == 412)
    customer = call(cus, "GET", f"/customers/{customer_id}")
    call(cus, "PATCH", f"/customers/{customer_id}", {"phone": "555-0199"}, {**WRITE, "If-Match": customer.header("etag")})
    ck.check("customers: cambiar un cliente no altera los pedidos", call(ord_, "GET", f"/orders/{order['order_id']}").body == old)

    # 7. Caída de customers y de catalog: la creación da 503 sin guardar; las lecturas siguen
    orders_now = call(ord_, "GET", "/orders?limit=1").body["total"]
    for name in ("customers", "catalog"):
        svc[name].stop()
        r = call(ord_, "POST", "/orders", body, WRITE)
        leaks = [x for x in ("127.0.0.1", "Traceback", "http://") if r.body and x in str(r.body)]
        ck.check(f"caída de {name}: la creación da 503 dependency_unavailable en < 5 s", r.status == 503 and r.body["error"]["code"] == "dependency_unavailable" and r.header("retry-after") == "5" and r.elapsed < 5 and not leaks, f"status={r.status} {r.elapsed:.2f}s fugas={leaks}")
        ck.check(f"caída de {name}: no se guardó nada y las lecturas siguen", call(ord_, "GET", "/orders?limit=1").body["total"] == orders_now and call(ord_, "GET", f"/orders/{order['order_id']}").status == 200)
        svc[name].start()
        r = call(ord_, "POST", "/orders", body, WRITE)
        orders_now += 1 if r.status == 201 else 0
        ck.check(f"caída de {name}: al volver, la creación funciona sin reiniciar orders", r.status == 201, f"status={r.status}")

    # 8. Caída de Redis: nada se cae; las escrituras terminan y los listados salen de la base de datos
    redis_proxy.cut()
    for name, path in (("catalog", "/products?limit=1"), ("customers", "/customers?limit=1"), ("orders", "/orders?limit=1")):
        r = call(svc[name].base, "GET", path)
        ck.check(f"caída de Redis: {name} sigue listando", r.status == 200 and r.elapsed < 2, f"{r.elapsed:.2f}s")
    r = call(ord_, "POST", "/orders", body, WRITE)
    ck.check("caída de Redis: la creación de pedidos termina con éxito", r.status == 201, f"status={r.status}")
    ready = call(ord_, "GET", "/health/ready")
    ck.check("caída de Redis: /health/ready informa cache degraded sin fallar", ready.status == 200 and ready.body["cache"] == "degraded")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--northwind-sql", help="ruta del northwind.sql real; sin ella se usan los datos de muestra")
    parser.add_argument("--hold", type=int, default=0, metavar="SEGUNDOS", help="al terminar, dejar todo en marcha ese tiempo (para recorrer la interfaz a mano)")
    parser.add_argument("--keep-logs", action="store_true", help="no borrar los registros de los servicios")
    args = parser.parse_args()
    real = bool(args.northwind_sql or os.environ.get("NORTHWIND_SQL_PATH"))
    sql_path = args.northwind_sql or os.environ.get("NORTHWIND_SQL_PATH")
    if real and not Path(sql_path).is_file():
        raise SystemExit(f"No existe {sql_path}")

    import pgserver
    from fakeredis import TcpFakeServer
    from sqlalchemy import create_engine, text

    work = Path(tempfile.mkdtemp(prefix="northwind-e2e-"))
    pg = pgserver.get_server(work / "pg")
    url = pg.get_uri().replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    with engine.begin() as conn:
        for schema in SERVICES:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine.dispose()

    redis_port = free_port()
    redis_server = TcpFakeServer(("127.0.0.1", redis_port), server_type="redis")
    threading.Thread(target=redis_server.serve_forever, daemon=True).start()
    redis_proxy = TcpProxy(redis_port)

    ports = {name: free_port() for name in SERVICES}
    base_env = {**os.environ, "DATABASE_URL": url, "REDIS_URL": f"redis://127.0.0.1:{redis_proxy.port}/0", "WRITE_API_KEY": KEY,
                # Valores explícitos: así un .env local del servicio no cambia la prueba.
                "BUSINESS_TIMEZONE": "UTC", "CACHE_TTL_SECONDS": "30", "DB_CONNECT_TIMEOUT_SECONDS": "3",
                "REDIS_TIMEOUT_SECONDS": "0.5", "NORTHWIND_SQL_PATH": ""}
    for leftover in ("PYTHONPATH", "TEST_DATABASE_URL"):
        base_env.pop(leftover, None)
    envs = {
        "catalog": base_env, "customers": base_env,
        "orders": {**base_env, "CUSTOMERS_BASE_URL": f"http://127.0.0.1:{ports['customers']}", "CATALOG_BASE_URL": f"http://127.0.0.1:{ports['catalog']}", "UPSTREAM_TIMEOUT_SECONDS": "2"},
    }
    services = {name: Service(name, ports[name], envs[name], work) for name in SERVICES}
    web_port = free_port()
    web_env = {
        **base_env,
        **{f"{n.upper()}_BASE_URL": f"http://127.0.0.1:{ports[n]}" for n in SERVICES},
        **{f"{n.upper()}_WRITE_API_KEY": KEY for n in SERVICES},
        "UPSTREAM_TIMEOUT_SECONDS": "2",
    }
    services["web"] = Service("web", web_port, web_env, work)
    checker = Checker()
    try:
        for name, service in services.items():
            if name == "web":
                continue
            fixture = ROOT / "services" / name / "tests" / "fixtures" / "northwind_sample.sql"
            service.run("-m", "alembic", "upgrade", "head")
            service.run("-m", "app.seed", "--file", sql_path if real else str(fixture))
            service.start()
        print("Servicios en marcha: " + ", ".join(f"{n}:{s.port}" for n, s in services.items()) + f" | datos: {'reales' if real else 'de muestra'}\n")
        scenarios(checker, services, redis_proxy, EXPECTED["real" if real else "sample"], real)
        services["web"].start()
        web_scenarios(checker, services, KEY)
        if args.hold:
            print(f"\nInterfaz en http://127.0.0.1:{services['web'].port}/ durante {args.hold} s (Ctrl+C para terminar)")
            try:
                time.sleep(args.hold)
            except KeyboardInterrupt:
                pass
    finally:
        for service in services.values():
            service.stop()
        redis_proxy.cut()
        redis_server.shutdown()
        pg.cleanup()
        if not args.keep_logs and not checker.failed:
            for log in work.glob("*.log"):
                log.unlink(missing_ok=True)
    if checker.failed:
        print(f"\nRegistros de los servicios en {work}")
    return checker.summary()


if __name__ == "__main__":
    sys.exit(main())
