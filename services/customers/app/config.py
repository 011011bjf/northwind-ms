"""Configuración del servicio. Todo proviene de variables de entorno (principio IV)."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Lo mínimo para tocar la base de datos (migraciones y carga inicial)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    db_connect_timeout_seconds: float = Field(default=3, gt=0)
    northwind_sql_path: str | None = None


class Settings(DatabaseSettings):
    """Configuración completa del servicio; falla al arrancar si falta algo obligatorio."""

    redis_url: str
    write_api_key: SecretStr = Field(min_length=1)
    cache_ttl_seconds: int = Field(default=30, gt=0)
    redis_timeout_seconds: float = Field(default=0.5, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
