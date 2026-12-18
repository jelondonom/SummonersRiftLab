"""Configuración: la API key se lee del entorno, nunca del código."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class RiotSettings(BaseSettings):
    """Variables de entorno para Riot API."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    riot_api_key: SecretStr
    # Límites de la dev/personal key (por host)
    requests_per_second: int = 20
    requests_per_two_minutes: int = 100
