"""Configuración de la API, leída de variables de entorno `SRL_API_*` y `DATABASE_URL`.

Los valores por defecto son los de producción: si falta una variable, la API queda más
cerrada, no más abierta. No se lee ningún `.env` desde aquí.
"""

import os
from collections.abc import Mapping
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

LOCAL_WEB_ORIGIN = "http://localhost:3000"
DATABASE_PREFIX = "postgresql+psycopg://"


class Settings(BaseModel):
    """Ajustes inmutables y validados. Un valor inválido impide arrancar."""

    # `hide_input_in_errors`: un error de validación no debe imprimir la contraseña de la base.
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    environment: Literal["local", "production"] = "production"
    cors_origins: tuple[str, ...] = ()
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: SecretStr | None = None  # obligatoria al arrancar en producción
    rate_limit_per_minute: int = Field(default=120, ge=0)  # por IP en /v1; 0 lo apaga

    @field_validator("database_url")
    @classmethod
    def _psycopg_url(cls, url: SecretStr | None) -> SecretStr | None:
        if url is not None and not url.get_secret_value().startswith(DATABASE_PREFIX):
            raise ValueError(f"DATABASE_URL debe empezar por {DATABASE_PREFIX}")
        return url

    @field_validator("cors_origins")
    @classmethod
    def _exact_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        """Solo orígenes exactos (`esquema://host[:puerto]`): sin comodines ni rutas."""
        for origin in origins:
            parts = urlsplit(origin)
            if (
                parts.scheme not in ("http", "https")
                or not parts.netloc
                or "*" in origin
                or "@" in origin
                or origin != f"{parts.scheme}://{parts.netloc}"
            ):
                raise ValueError(f"origen CORS no válido: {origin!r}")
        return origins

    @field_validator("allowed_hosts")
    @classmethod
    def _explicit_hosts(cls, hosts: tuple[str, ...]) -> tuple[str, ...]:
        if not hosts or any("*" in host for host in hosts):
            raise ValueError("allowed_hosts exige nombres explícitos, sin comodines")
        return hosts

    @model_validator(mode="after")
    def _https_in_production(self) -> Self:
        if self.environment == "production" and any(
            not origin.startswith("https://") for origin in self.cors_origins
        ):
            raise ValueError("en producción los orígenes CORS deben ser https")
        return self

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Self:
        """Construye los ajustes desde el entorno. Las listas van separadas por comas."""
        env = os.environ if env is None else env
        data: dict[str, object] = {}
        if environment := env.get("SRL_API_ENV"):
            data["environment"] = environment
        if log_level := env.get("SRL_API_LOG_LEVEL"):
            data["log_level"] = log_level.upper()
        if (hosts := env.get("SRL_API_ALLOWED_HOSTS")) is not None:
            data["allowed_hosts"] = _split(hosts)
        if (origins := env.get("SRL_API_CORS_ORIGINS")) is not None:
            data["cors_origins"] = _split(origins)
        elif data.get("environment") == "local":
            data["cors_origins"] = (LOCAL_WEB_ORIGIN,)
        if rate_limit := env.get("SRL_API_RATE_LIMIT"):
            data["rate_limit_per_minute"] = rate_limit
        if database_url := env.get("DATABASE_URL"):
            data["database_url"] = database_url
        return cls.model_validate(data)


def _split(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())
