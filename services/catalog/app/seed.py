"""Carga inicial del catálogo desde northwind.sql.

El archivo completo NO se ejecuta (contiene DROP TABLE de todo Northwind): solo se extraen
los INSERT de categories, suppliers y products y se insertan en el esquema `catalog`.

Uso:  python -m app.seed --file ruta/a/northwind.sql
"""

import argparse
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import Category, Product, Supplier

_INSERT_RE = re.compile(r"^INSERT INTO (categories|suppliers|products) VALUES \(", re.MULTILINE)
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
_COLUMNS = {"categories": 4, "suppliers": 12, "products": 10}
_CENTS = Decimal("0.01")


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


def _category(v: list[Any]) -> dict[str, Any]:
    return {"category_id": v[0], "category_name": v[1], "description": v[2], "version": 1}


def _supplier(v: list[Any]) -> dict[str, Any]:
    keys = (
        "supplier_id", "company_name", "contact_name", "contact_title", "address",
        "city", "region", "postal_code", "country", "phone",
    )
    return {**dict(zip(keys, v[:10], strict=True)), "version": 1}  # fax y web se descartan


def _product(v: list[Any]) -> dict[str, Any]:
    if v[2] is None or v[3] is None:
        raise ValueError(f"products: el producto {v[0]} no tiene supplier_id o category_id")
    return {
        "product_id": v[0],
        "product_name": v[1],
        "supplier_id": v[2],  # en el origen supplier_id va antes que category_id
        "category_id": v[3],
        "quantity_per_unit": v[4],
        "unit_price": Decimal(str(v[5])).quantize(_CENTS, rounding=ROUND_HALF_UP),
        "units_in_stock": v[6],
        "units_on_order": v[7],
        "reorder_level": v[8],
        "discontinued": bool(v[9]),
        "version": 1,
    }


_CONVERTERS = {"categories": _category, "suppliers": _supplier, "products": _product}


def parse_northwind_sql(sql: str) -> dict[str, list[dict[str, Any]]]:
    """Extrae y convierte las filas de las tres tablas del catálogo."""
    result: dict[str, list[dict[str, Any]]] = {"categories": [], "suppliers": [], "products": []}
    for match in _INSERT_RE.finditer(sql):
        table = match.group(1)
        values, end = _read_values(sql, match.end(), table)
        if sql[end : end + 1] != ";":
            raise ValueError(f"{table}: falta ';' al final de la sentencia")
        if len(values) != _COLUMNS[table]:
            raise ValueError(
                f"{table}: se esperaban {_COLUMNS[table]} columnas y llegaron {len(values)}"
            )
        result[table].append(_CONVERTERS[table](values))
    return result


_LOAD_ORDER = (
    ("categories", Category, "category_id"),
    ("suppliers", Supplier, "supplier_id"),
    ("products", Product, "product_id"),
)


def load_northwind(session: Session, parsed: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Inserta las filas (idempotente) y reajusta las secuencias. Devuelve las filas nuevas."""
    inserted: dict[str, int] = {}
    for table, model, pk in _LOAD_ORDER:
        rows = parsed[table]
        count = 0
        if rows:
            stmt = (
                pg_insert(model.__table__)
                .values(rows)
                .on_conflict_do_nothing(index_elements=[pk])
                .returning(model.__table__.c[pk])
            )
            count = len(session.execute(stmt).all())
        inserted[table] = count
        session.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('catalog.{table}', '{pk}'), "
                f"(SELECT COALESCE(MAX({pk}), 1) FROM catalog.{table}))"
            )
        )
    session.commit()
    return inserted


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - CLI
    from app.config import DatabaseSettings
    from app.db import build_engine

    parser = argparse.ArgumentParser(description="Carga inicial del catálogo desde northwind.sql")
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
