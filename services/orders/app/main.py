import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.cache import ListCache, build_redis_client
from app.clients import Upstreams
from app.config import Settings, get_settings
from app.db import build_engine, build_session_factory
from app.errors import register_error_handlers
from app.routers import health, orders
from app.schemas import set_business_timezone
from app.security import install_write_key_guard


def create_app(
    settings: Settings | None = None,
    cache: ListCache | None = None,
    upstreams: Upstreams | None = None,
) -> FastAPI:
    """Fábrica de la aplicación. Falla al arrancar si falta configuración obligatoria."""
    logging.basicConfig(level=logging.INFO)
    settings = settings or get_settings()
    set_business_timezone(settings.business_timezone)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.upstreams.close()

    app = FastAPI(title="Orders Service", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = build_engine(settings.database_url, settings.db_connect_timeout_seconds)
    app.state.session_factory = build_session_factory(app.state.engine)
    app.state.cache = cache or ListCache(
        build_redis_client(settings.redis_url, settings.redis_timeout_seconds),
        settings.cache_ttl_seconds,
    )
    app.state.upstreams = upstreams or Upstreams(
        settings.customers_base_url, settings.catalog_base_url, settings.upstream_timeout_seconds
    )

    register_error_handlers(app)
    install_write_key_guard(app)
    app.include_router(health.router)
    app.include_router(orders.router)
    return app
