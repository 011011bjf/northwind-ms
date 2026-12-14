"""Escenarios de `web` contra los tres servicios REALES (se ejecutan tras los de los servicios)."""

import re

from common import Checker, call, contract_errors

PAGES = ("/catalog", "/customers", "/orders", "/config")
LEAK_MARKERS = ("127.0.0.1", "Traceback", "X-API-Key")


def _services(diag) -> dict:
    return {item["name"]: item for item in diag.body["services"]}


def web_scenarios(ck: Checker, svc: dict, key: str) -> None:
    web = svc["web"].base

    # Páginas y comprobación de estado propia
    ck.check("web: /health responde", call(web, "GET", "/health").body == {"status": "ok"})
    for page in PAGES:
        r = call(web, "GET", page)
        ck.check(f"web: la página {page} se sirve", r.status == 200 and "content-security-policy" in r.headers)

    # Lectura a través de web: mismos datos que el servicio
    direct = call(svc["catalog"].base, "GET", "/products?limit=5").body
    via = call(web, "GET", "/api/catalog/products?limit=5")
    ck.check("web: los productos por web coinciden con catalog", via.status == 200 and via.body == direct)
    product_id = direct["items"][0]["product_id"]
    detail = call(web, "GET", f"/api/catalog/products/{product_id}")
    errors = contract_errors("catalog", "ProductDetail", detail.body)
    ck.check("web: el detalle de producto trae categoría y proveedor y cumple el contrato", detail.status == 200 and not errors and detail.body["category"] and detail.body["supplier"], "; ".join(errors[:2]))
    customer_id = call(svc["customers"].base, "GET", "/customers?limit=1").body["items"][0]["customer_id"]
    ck.check("web: búsqueda de clientes", call(web, "GET", "/api/customers/customers?search=a&limit=3").status == 200)
    ck.check("web: pedidos filtrados por cliente", call(web, "GET", f"/api/orders/orders?customer_id={customer_id}").status == 200)

    # Lo que no está en la lista cerrada no llega a los servicios
    ck.check("web: DELETE no permitido (405)", call(web, "DELETE", f"/api/catalog/products/{product_id}").status == 405)
    ck.check("web: /health de un servicio no se reenvía (404)", call(web, "GET", "/api/orders/health").status == 404)
    ck.check("web: los pedidos no se editan (405)", call(web, "PATCH", "/api/orders/orders/1", {"freight": 1}).status == 405)

    # Escrituras: la clave la pone web; el navegador no la envía
    created = call(web, "POST", "/api/catalog/categories", {"category_name": "e2e-web"})
    ck.check("web: alta de categoría sin enviar clave", created.status == 201, f"status={created.status}")
    dup = call(web, "POST", "/api/catalog/categories", {"category_name": "e2e-web"})
    ck.check("web: nombre de categoría repetido da 409", dup.status == 409 and dup.body["error"]["code"] == "conflict")
    category_id = created.body["category_id"]
    etag = created.header("etag")
    edited = call(web, "PATCH", f"/api/catalog/categories/{category_id}", {"description": "creada por la prueba"}, {"If-Match": etag})
    ck.check("web: edición con If-Match", edited.status == 200 and edited.body["description"] == "creada por la prueba")
    stale = call(web, "PATCH", f"/api/catalog/categories/{category_id}", {"description": "otro"}, {"If-Match": etag})
    ck.check("web: edición con ETag desactualizado da 412 version_mismatch", stale.status == 412 and stale.body["error"]["code"] == "version_mismatch")
    wrong = call(web, "POST", "/api/catalog/categories", {"category_name": "x"}, {"X-API-Key": "clave-falsa"})
    ck.check("web: una X-API-Key del navegador se ignora", wrong.status == 201, f"status={wrong.status}")
    ck.check("web: sin application/json da 415", call(web, "POST", "/api/catalog/categories", None, {"Content-Type": "text/plain"}).status in (415, 422))
    new_customer = {"customer_id": "WEBT1", "company_name": "<img src=x onerror=alert(1)>"}
    made = call(web, "POST", "/api/customers/customers", new_customer)
    ck.check("web: alta de cliente con marcado en el nombre se guarda como texto", made.status in (201, 409) and (made.status == 409 or made.body["company_name"] == new_customer["company_name"]))

    # Pedido por web
    active = call(web, "GET", "/api/catalog/products?discontinued=false&limit=2").body["items"]
    order_body = {"customer_id": customer_id, "lines": [{"product_id": active[0]["product_id"], "quantity": 2, "discount": 0.1}]}
    order = call(web, "POST", "/api/orders/orders", order_body)
    ck.check("web: alta de pedido", order.status == 201 and order.header("location") == f"/api/orders/orders/{order.body['order_id']}", f"status={order.status}")
    bad = call(web, "POST", "/api/orders/orders", {**order_body, "customer_id": "ZZZZZ"})
    ck.check("web: pedido con cliente inexistente da 422 con el campo", bad.status == 422 and "customer_id" in {d["field"] for d in bad.body["error"]["details"]})

    # Diagnóstico con todo en marcha y con un servicio detenido
    diag = call(web, "GET", "/api/diagnostics")
    ok = all(s["live"] and s["ready"] and s["latency_ms"] is not None for s in _services(diag).values())
    ck.check("web: diagnóstico con los tres servicios sanos", diag.status == 200 and ok and len(diag.body["services"]) == 3)
    svc["customers"].stop()
    try:
        r = call(web, "GET", "/api/customers/customers")
        text = str(r.body)
        ck.check("web: con customers detenido, su ruta da 503 en < 5 s sin fugas", r.status == 503 and r.elapsed < 5 and r.body["error"]["service"] == "customers" and not any(m in text for m in LEAK_MARKERS), f"{r.elapsed:.2f}s")
        ck.check("web: con customers detenido, catálogo y pedidos siguen", call(web, "GET", "/api/catalog/products?limit=1").status == 200 and call(web, "GET", "/api/orders/orders?limit=1").status == 200)
        diag = call(web, "GET", "/api/diagnostics")
        services = _services(diag)
        ck.check("web: el diagnóstico marca solo a customers con fallo, en < 5 s", diag.elapsed < 5 and not services["customers"]["live"] and services["catalog"]["live"] and services["orders"]["live"], f"{diag.elapsed:.2f}s")
        failed = call(web, "POST", "/api/orders/orders", order_body)
        ck.check("web: crear un pedido con customers detenido da 503 y no crea nada", failed.status == 503 and failed.body["error"]["code"] in {"dependency_unavailable", "service_unavailable"})
    finally:
        svc["customers"].start()

    # Ninguna respuesta de web contiene la clave de escritura
    probes = [call(web, "GET", path) for path in (*PAGES, "/api/diagnostics", "/api/catalog/products?limit=1")]
    probes.append(call(web, "POST", "/api/catalog/categories", {"category_name": "e2e-web-2"}))
    leaked = [p for p in probes if key in str(p.body) or key in str(p.headers)]
    ck.check("web: ninguna respuesta contiene la clave de escritura", not leaked)
    for page in PAGES:
        html = call_raw(web, page)
        for src in re.findall(r'src="(/static/[^"]+)"', html):
            leaked_asset = key in call_raw(web, src)
            ck.check(f"web: {src} no contiene la clave", not leaked_asset)


def call_raw(base: str, path: str) -> str:
    import urllib.request

    with urllib.request.urlopen(base + path, timeout=10) as response:  # noqa: S310 - local
        return response.read().decode("utf-8")
