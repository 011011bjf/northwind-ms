"""Configuración del servicio. Todo proviene de variables de entorno (principio IV)."""

from functools import lru_cache
from typing import Annotated

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _base_url(value: AnyHttpUrl) -> str:
    """Dirección base sin barra final, para componer rutas con seguridad."""
    return str(value).rstrip("/")


BaseUrl = Annotated[AnyHttpUrl, AfterValidator(_base_url)]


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
    customers_base_url: BaseUrl
    catalog_base_url: BaseUrl
    upstream_timeout_seconds: float = Field(default=2, gt=0)
    cache_ttl_seconds: int = Field(default=30, gt=0)
    redis_timeout_seconds: float = Field(default=0.5, gt=0)
    business_timezone: str = "UTC"

    @field_validator("business_timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise ValueError(f"Zona horaria desconocida: {value}") from exc
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
