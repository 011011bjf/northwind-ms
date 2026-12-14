"""Cliente HTTP hacia `customers` y `catalog` (research.md, puntos 6 y 7).

Solo se consulta por REST (Principio II). La fase de validación tiene un único plazo total; al
primer fallo, o al vencer el plazo, se abandonan las llamadas pendientes y se responde 503. Un
servicio que responde 404 no es un fallo: significa «no existe».
"""

import logging
import re
import time
from concurrent.futures import FIRST_EXCEPTION, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

import httpx
from fastapi import Request

from app.errors import dependency_unavailable

logger = logging.getLogger("orders.clients")

CUSTOMERS = "clientes"
CATALOG = "catálogo"
MAX_WORKERS = 10
_CUSTOMER_ID = re.compile(r"^[A-Z0-9]{5}$")
_CENTS = Decimal("0.01")
_MONEY_MAX = Decimal("99999999.99")


class UpstreamError(Exception):
    """Un servicio del que depende la creación no respondió como se esperaba."""

    def __init__(self, service: str) -> None:
        super().__init__(service)
        self.service = service


@dataclass(frozen=True)
class ProductInfo:
    product_id: int
    unit_price: Decimal
    discontinued: bool


@dataclass(frozen=True)
class Validation:
    """`customer_id` es None si el cliente no existe; `products[id]` es None si no existe."""

    customer_id: str | None
    products: dict[int, ProductInfo | None]


def _money(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("importe no numérico")
    try:
        amount = Decimal(str(value)).quantize(_CENTS, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError("importe inválido") from exc
    if amount < 0 or amount > _MONEY_MAX:
        raise ValueError("importe fuera de rango")
    return amount


class Upstreams:
    def __init__(
        self,
        customers_base_url: str,
        catalog_base_url: str,
        timeout_seconds: float,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._customers = customers_base_url.rstrip("/")
        self._catalog = catalog_base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._http = httpx.Client(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    # ---- llamadas individuales ----

    def _get(self, service: str, url: str) -> dict | None:
        """Cuerpo JSON si 200; None si 404; UpstreamError en cualquier otro caso."""
        try:
            response = self._http.get(url)
        except httpx.HTTPError as exc:
            logger.warning("Servicio de %s no disponible (%s)", service, type(exc).__name__)
            raise UpstreamError(service) from exc
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            logger.warning("Servicio de %s respondió HTTP %s", service, response.status_code)
            raise UpstreamError(service)
        try:
            body = response.json()
        except ValueError as exc:
            logger.warning("Servicio de %s devolvió JSON inválido", service)
            raise UpstreamError(service) from exc
        if not isinstance(body, dict):
            raise UpstreamError(service)
        return body

    def _fetch_customer(self, customer_id: str) -> str | None:
        if not _CUSTOMER_ID.fullmatch(customer_id):  # nunca se inserta en la ruta algo sin validar
            raise ValueError("customer_id sin normalizar")
        body = self._get(CUSTOMERS, f"{self._customers}/customers/{customer_id}")
        if body is None:
            return None
        canonical = body.get("customer_id")
        if not isinstance(canonical, str) or not _CUSTOMER_ID.fullmatch(canonical):
            logger.warning("Servicio de %s devolvió un cliente sin customer_id válido", CUSTOMERS)
            raise UpstreamError(CUSTOMERS)
        return canonical

    def _fetch_product(self, product_id: int) -> ProductInfo | None:
        if not isinstance(product_id, int) or isinstance(product_id, bool) or not 1 <= product_id <= 32767:
            raise ValueError("product_id fuera de rango")
        body = self._get(CATALOG, f"{self._catalog}/products/{product_id}")
        if body is None:
            return None
        try:
            discontinued = body["discontinued"]
            if not isinstance(discontinued, bool):
                raise ValueError("discontinued no es booleano")
            return ProductInfo(product_id, _money(body["unit_price"]), discontinued)
        except (KeyError, ValueError) as exc:
            logger.warning("Servicio de %s devolvió un producto sin los campos esperados", CATALOG)
            raise UpstreamError(CATALOG) from exc

    # ---- fase de validación ----

    def validate(self, customer_id: str, product_ids: list[int]) -> Validation:
        """Consulta el cliente y cada producto distinto con un único plazo total.

        Lanza `AppError` 503 (`dependency_unavailable`) si cualquier llamada falla o si el plazo
        vence; esa prioridad se mantiene aunque otra consulta ya haya dicho «no existe».
        """
        distinct = sorted(set(product_ids))
        deadline = time.monotonic() + self._timeout
        executor = ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(distinct) + 1))
        customer_future = executor.submit(self._fetch_customer, customer_id)
        product_futures: dict[int, Future] = {pid: executor.submit(self._fetch_product, pid) for pid in distinct}
        everything = [customer_future, *product_futures.values()]
        try:
            done, pending = wait(everything, timeout=max(0.0, deadline - time.monotonic()), return_when=FIRST_EXCEPTION)
            for future in done:
                error = future.exception()
                if isinstance(error, UpstreamError):
                    raise dependency_unavailable(error.service)
                if error is not None:
                    raise error
            if pending:  # el plazo total venció con llamadas sin terminar
                service = CUSTOMERS if customer_future in pending else CATALOG
                logger.warning("Plazo total agotado esperando al servicio de %s", service)
                raise dependency_unavailable(service)
            return Validation(
                customer_future.result(), {pid: f.result() for pid, f in product_futures.items()}
            )
        finally:
            # No se espera a las llamadas en vuelo: acaban solas dentro de su propio plazo.
            executor.shutdown(wait=False, cancel_futures=True)


def get_upstreams(request: Request) -> Upstreams:
    return request.app.state.upstreams
