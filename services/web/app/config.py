"""Configuración del servicio. Todo proviene de variables de entorno (principio IV)."""

from functools import lru_cache
from typing import Annotated

from pydantic import AfterValidator, AnyHttpUrl, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_NAMES = ("catalog", "customers", "orders")

# Nombre del servicio tal como se muestra a la persona usuaria (nunca su dirección).
DISPLAY_NAMES = {"catalog": "catálogo", "customers": "clientes", "orders": "pedidos"}


def _base_url(value: AnyHttpUrl) -> str:
    """Dirección base sin barra final, para componer rutas con seguridad."""
    return str(value).rstrip("/")


BaseUrl = Annotated[AnyHttpUrl, AfterValidator(_base_url)]


class Settings(BaseSettings):
    """Falla al arrancar si falta algo obligatorio."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    catalog_base_url: BaseUrl
    customers_base_url: BaseUrl
    orders_base_url: BaseUrl
    catalog_write_api_key: SecretStr = Field(min_length=1)
    customers_write_api_key: SecretStr = Field(min_length=1)
    orders_write_api_key: SecretStr = Field(min_length=1)
    catalog_public_url: str | None = None
    customers_public_url: str | None = None
    orders_public_url: str | None = None
    upstream_timeout_seconds: float = Field(default=2, gt=0)
    max_body_bytes: int = Field(default=262144, gt=0)

    def base_url(self, service: str) -> str:
        return getattr(self, f"{service}_base_url")

    def write_key(self, service: str) -> str:
        return getattr(self, f"{service}_write_api_key").get_secret_value()

    def public_url(self, service: str) -> str | None:
        value = getattr(self, f"{service}_public_url")
        return value.strip() or None if value else None


@lru_cache
def get_settings() -> Settings:
    return Settings()
