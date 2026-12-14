"""Engine y sesiones de SQLAlchemy 2."""

import math
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

SCHEMA = "customers"


def normalize_url(url: str) -> str:
    """Acepta `postgresql://` y lo convierte al driver psycopg 3."""
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


# Un pool pequeño y acotado: cada servicio abre como mucho POOL_SIZE + MAX_OVERFLOW conexiones.
POOL_SIZE = 5
MAX_OVERFLOW = 10


def build_engine(
    database_url: str,
    connect_timeout_seconds: float,
    *,
    pool_size: int = POOL_SIZE,
    max_overflow: int = MAX_OVERFLOW,
) -> Engine:
    connect_timeout = max(1, math.ceil(connect_timeout_seconds))
    return create_engine(
        normalize_url(database_url),
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        # Esperar una conexión libre no puede durar más que conectar: con el pool agotado la
        # petición falla enseguida (503) en lugar de quedarse colgada los 30 s por defecto.
        pool_timeout=connect_timeout,
        connect_args={
            "connect_timeout": connect_timeout,
            "options": f"-c search_path={SCHEMA}",
        },
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def get_session(request: Request) -> Iterator[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory() as session:
        yield session
