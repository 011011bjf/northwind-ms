import logging

from fastapi import FastAPI

from app.cache import ListCache, build_redis_client
from app.config import Settings, get_settings
from app.db import build_engine, build_session_factory
from app.errors import register_error_handlers
from app.routers import categories, health, products, suppliers
from app.security import install_write_key_guard


def create_app(settings: Settings | None = None, cache: ListCache | None = None) -> FastAPI:
    """Fábrica de la aplicación. Falla al arrancar si falta configuración obligatoria."""
    logging.basicConfig(level=logging.INFO)
    settings = settings or get_settings()

    app = FastAPI(title="Catalog Service", version="1.0.0")
    app.state.settings = settings
    app.state.engine = build_engine(settings.database_url, settings.db_connect_timeout_seconds)
    app.state.session_factory = build_session_factory(app.state.engine)
    app.state.cache = cache or ListCache(
        build_redis_client(settings.redis_url, settings.redis_timeout_seconds),
        settings.cache_ttl_seconds,
    )

    register_error_handlers(app)
    install_write_key_guard(app)
    app.include_router(health.router)
    app.include_router(products.router)
    app.include_router(categories.router)
    app.include_router(suppliers.router)
    return app
