"""Carga inicial de clientes desde northwind.sql.

El archivo completo NO se ejecuta (contiene DROP TABLE de todo Northwind): solo se extraen
los INSERT de `customers` y se insertan en el esquema `customers`.

Uso:  python -m app.seed --file ruta/a/northwind.sql
"""

import argparse
import re
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import Customer

_INSERT_RE = re.compile(r"^INSERT INTO customers VALUES \(", re.MULTILINE)
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
_COLUMNS = 11  # customer_id, company_name, contact_name, contact_title, address, city, region,
#               postal_code, country, phone, fax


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


def _customer(v: list[Any]) -> dict[str, Any]:
    keys = (
        "customer_id", "company_name", "contact_name", "contact_title", "address",
        "city", "region", "postal_code", "country", "phone",
    )
    return {**dict(zip(keys, v[:10], strict=True)), "version": 1}  # el fax se descarta


def parse_northwind_sql(sql: str) -> dict[str, list[dict[str, Any]]]:
    """Extrae y convierte las filas de clientes."""
    rows: list[dict[str, Any]] = []
    for match in _INSERT_RE.finditer(sql):
        values, end = _read_values(sql, match.end(), "customers")
        if sql[end : end + 1] != ";":
            raise ValueError("customers: falta ';' al final de la sentencia")
        if len(values) != _COLUMNS:
            raise ValueError(f"customers: se esperaban {_COLUMNS} columnas y llegaron {len(values)}")
        rows.append(_customer(values))
    return {"customers": rows}


def load_northwind(session: Session, parsed: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Inserta las filas (idempotente). Devuelve las filas nuevas."""
    rows = parsed["customers"]
    count = 0
    if rows:
        stmt = (
            pg_insert(Customer.__table__)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["customer_id"])
            .returning(Customer.__table__.c.customer_id)
        )
        count = len(session.execute(stmt).all())
    session.commit()
    return {"customers": count}


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - CLI
    from app.config import DatabaseSettings
    from app.db import build_engine

    parser = argparse.ArgumentParser(description="Carga inicial de clientes desde northwind.sql")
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
