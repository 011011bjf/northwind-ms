"""Servicios `customers` y `catalog` simulados con `httpx.MockTransport`.

Las respuestas se parecen a las reales y se validan contra sus contratos
(`tests/contract/test_consumed_contracts.py`).
"""

import re
import time

import httpx


def customer_body(customer_id: str = "ALFKI", company_name: str = "Alfreds Futterkiste") -> dict:
    return {
        "customer_id": customer_id,
        "company_name": company_name,
        "contact_name": "Maria Anders",
        "contact_title": "Sales Representative",
        "address": "Obere Str. 57",
        "city": "Berlin",
        "region": None,
        "postal_code": "12209",
        "country": "Germany",
        "phone": "030-0074321",
        "version": 1,
    }


def product_body(product_id: int, unit_price: float = 18.0, discontinued: bool = False) -> dict:
    return {
        "product_id": product_id,
        "product_name": f"Producto {product_id}",
        "supplier_id": 1,
        "category_id": 1,
        "quantity_per_unit": "10 boxes",
        "unit_price": unit_price,
        "units_in_stock": 10,
        "units_on_order": 0,
        "reorder_level": 5,
        "discontinued": discontinued,
        "version": 1,
        "category": {"category_id": 1, "category_name": "Beverages", "description": None, "version": 1},
        "supplier": {
            "supplier_id": 1, "company_name": "Exotic Liquids", "contact_name": None, "contact_title": None,
            "address": None, "city": None, "region": None, "postal_code": None, "country": None,
            "phone": None, "version": 1,
        },
    }


class FakeServices:
    """Estado y comportamiento de los dos servicios consumidos."""

    def __init__(self) -> None:
        self.customers: dict[str, dict] = {"ALFKI": customer_body()}
        self.products: dict[int, dict] = {
            1: product_body(1, 18.0),
            2: product_body(2, 19.0),
            3: product_body(3, 10.0),
            5: product_body(5, 21.35, discontinued=True),
        }
        # modo por servicio: ok | down | error500 | slow | badjson | nofields | redirect
        self.mode = {"customers": "ok", "catalog": "ok"}
        self.slow_seconds = 5.0
        self.calls: list[str] = []

    def add_products(self, count: int, start: int = 100) -> list[int]:
        ids = list(range(start, start + count))
        for pid in ids:
            self.products[pid] = product_body(pid, 5.0)
        return ids

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(f"{request.url.host}{request.url.path}")
        service = "customers" if request.url.host.startswith("customers") else "catalog"
        mode = self.mode[service]
        if mode == "down":
            raise httpx.ConnectError("conexión rechazada", request=request)
        if mode == "slow":
            time.sleep(self.slow_seconds)
        if mode == "error500":
            return httpx.Response(500, json={"error": {"code": "internal_error", "message": "x"}})
        if mode == "badjson":
            return httpx.Response(200, content=b"<html>no es json</html>")
        if mode == "redirect":
            return httpx.Response(302, headers={"Location": "http://otro-sitio.example/"})
        match = re.fullmatch(r"/customers/([A-Z0-9]{5})", request.url.path) or re.fullmatch(
            r"/products/(\d+)", request.url.path
        )
        if match is None:
            return httpx.Response(404, json={"error": {"code": "not_found", "message": "no existe"}})
        key = match.group(1)
        found = self.customers.get(key) if service == "customers" else self.products.get(int(key))
        if found is None:
            return httpx.Response(404, json={"error": {"code": "not_found", "message": "no existe"}})
        if mode == "nofields":
            found = {k: v for k, v in found.items() if k not in ("unit_price", "discontinued", "customer_id")}
        return httpx.Response(200, json=found)
