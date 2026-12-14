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


def build_engine(database_url: str, connect_timeout_seconds: float) -> Engine:
    return create_engine(
        normalize_url(database_url),
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": max(1, math.ceil(connect_timeout_seconds)),
            "options": f"-c search_path={SCHEMA}",
        },
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def get_session(request: Request) -> Iterator[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory() as session:
        yield session
