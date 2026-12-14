"""Carga inicial de pedidos desde northwind.sql.

El archivo completo NO se ejecuta (contiene DROP TABLE de todo Northwind): solo se extraen los
INSERT de `orders` y `order_details` y se insertan en el esquema `orders`. No consulta a otros
servicios: son datos históricos (incluyen productos hoy descontinuados).

Uso:  python -m app.seed --file ruta/a/northwind.sql
"""

import argparse
import datetime as dt
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import Order, OrderLine

_INSERT_RE = re.compile(r"^INSERT INTO (orders|order_details) VALUES \(", re.MULTILINE)
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
# orders: order_id, customer_id, employee_id, order_date, required_date, shipped_date, ship_via,
#         freight, ship_name, ship_address, ship_city, ship_region, ship_postal_code, ship_country
# order_details: order_id, product_id, unit_price, quantity, discount
_COLUMNS = {"orders": 14, "order_details": 5}
_CENTS = Decimal("0.01")
_BATCH = {"orders": 500, "order_lines": 1500}  # 14 y 5 columnas: muy por debajo del límite de parámetros


def _cents(value: Any) -> Decimal:
    """Los importes de Northwind son `real`: se redondean a dos decimales (half-up)."""
    return Decimal(str(value)).quantize(_CENTS, rounding=ROUND_HALF_UP)


def _date(value: Any) -> dt.date | None:
    return None if value is None else dt.date.fromisoformat(value)


def _skip_whitespace(sql: str, pos: int) -> int:
    while pos < len(sql) and sql[pos] in " \t\r\n":
        pos += 1
    return pos


def _read_string(sql: str, pos: int, table: str) -> tuple[str, int]:
    """Lee un literal 'texto' (con '' como comilla escapada); `pos` apunta a la comilla de apertura."""
    pos += 1
    chunk: list[str] = []
    while True:
        if pos >= len(sql):
            raise ValueError(f"{table}: cadena de texto sin cerrar")
        if sql[pos] != "'":
            chunk.append(sql[pos])
            pos += 1
        elif sql[pos + 1 : pos + 2] == "'":
            chunk.append("'")
            pos += 2
        else:
            return "".join(chunk), pos + 1


def _read_scalar(sql: str, pos: int, table: str) -> tuple[Any, int]:
    """Lee un valor: texto entre comillas, NULL o número."""
    if sql[pos] == "'":
        return _read_string(sql, pos, table)
    if sql.startswith("NULL", pos):
        return None, pos + 4
    match = _NUMBER_RE.match(sql, pos)
    if not match:
        raise ValueError(f"{table}: valor no reconocido en la posición {pos}")
    token = match.group()
    return (Decimal(token) if re.search(r"[.eE]", token) else int(token)), match.end()


def _read_values(sql: str, pos: int, table: str) -> tuple[list[Any], int]:
    """Lee `v1, v2, ... );` desde `pos` (justo después del paréntesis de apertura)."""
    values: list[Any] = []
    while True:
        pos = _skip_whitespace(sql, pos)
        if pos >= len(sql):
            raise ValueError(f"{table}: sentencia INSERT sin terminar")
        value, pos = _read_scalar(sql, pos, table)
        values.append(value)
        pos = _skip_whitespace(sql, pos)
        char = sql[pos : pos + 1]
        pos += 1
        if char == ",":
            continue
        if char == ")":
            return values, pos
        raise ValueError(f"{table}: se esperaba ',' o ')' en la posición {pos - 1}")


def _order(v: list[Any]) -> dict[str, Any]:
    return {
        "order_id": v[0],
        "customer_id": v[1],  # employee_id (v[2]) y ship_via (v[6]) se descartan
        "order_date": _date(v[3]),
        "required_date": _date(v[4]),
        "shipped_date": _date(v[5]),
        "freight": _cents(v[7]),
        "ship_name": v[8],
        "ship_address": v[9],
        "ship_city": v[10],
        "ship_region": v[11],
        "ship_postal_code": v[12],
        "ship_country": v[13],
    }


def _line(v: list[Any]) -> dict[str, Any]:
    return {
        "order_id": v[0],
        "product_id": v[1],
        "unit_price": _cents(v[2]),
        "quantity": v[3],
        "discount": _cents(v[4]),
    }


_CONVERTERS = {"orders": _order, "order_details": _line}


def parse_northwind_sql(sql: str) -> dict[str, list[dict[str, Any]]]:
    """Extrae y convierte los pedidos y sus líneas."""
    result: dict[str, list[dict[str, Any]]] = {"orders": [], "order_lines": []}
    for match in _INSERT_RE.finditer(sql):
        table = match.group(1)
        values, end = _read_values(sql, match.end(), table)
        if sql[end : end + 1] != ";":
            raise ValueError(f"{table}: falta ';' al final de la sentencia")
        if len(values) != _COLUMNS[table]:
            raise ValueError(
                f"{table}: se esperaban {_COLUMNS[table]} columnas y llegaron {len(values)}"
            )
        key = "order_lines" if table == "order_details" else "orders"
        result[key].append(_CONVERTERS[table](values))
    return result


def _insert_in_batches(session: Session, model: Any, rows: list[dict[str, Any]], size: int, keys: list[str]) -> int:
    inserted = 0
    for start in range(0, len(rows), size):
        stmt = (
            pg_insert(model.__table__)
            .values(rows[start : start + size])
            .on_conflict_do_nothing(index_elements=keys)
            .returning(*(model.__table__.c[k] for k in keys))
        )
        inserted += len(session.execute(stmt).all())
    return inserted


def load_northwind(session: Session, parsed: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Inserta pedidos y líneas en una sola transacción (idempotente) y reajusta la secuencia."""
    try:
        inserted = {
            "orders": _insert_in_batches(session, Order, parsed["orders"], _BATCH["orders"], ["order_id"]),
            "order_lines": _insert_in_batches(
                session, OrderLine, parsed["order_lines"], _BATCH["order_lines"], ["order_id", "product_id"]
            ),
        }
        session.execute(
            text(
                "SELECT setval(pg_get_serial_sequence('orders.orders', 'order_id'), m.max_id) "
                "FROM (SELECT max(order_id) AS max_id FROM orders.orders) m WHERE m.max_id IS NOT NULL"
            )
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return inserted


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - CLI
    from app.config import DatabaseSettings
    from app.db import build_engine

    parser = argparse.ArgumentParser(description="Carga inicial de pedidos desde northwind.sql")
    parser.add_argument("--file", help="ruta de northwind.sql (o NORTHWIND_SQL_PATH)")
    args = parser.parse_args(argv)

    settings = DatabaseSettings()
    path = args.file or settings.northwind_sql_path
    if not path:
        print("Indique --file o la variable NORTHWIND_SQL_PATH", file=sys.stderr)
        return 2
    sql = Path(path).read_text(encoding="utf-8")
    parsed = parse_northwind_sql(sql)
    engine = build_engine(settings.database_url, settings.db_connect_timeout_seconds)
    with Session(engine) as session:
        inserted = load_northwind(session, parsed)
    print("Filas nuevas:", inserted, "| leídas:", {k: len(v) for k, v in parsed.items()})
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
