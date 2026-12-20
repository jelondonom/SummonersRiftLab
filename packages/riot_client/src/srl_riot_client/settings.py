"""Configuración: la API key se lee del entorno, nunca del código."""

from pydantic import PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class RiotSettings(BaseSettings):
    """Variables de entorno para Riot API."""

    # hide_input_in_errors: un error de validación no debe mostrar valores del .env
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    riot_api_key: SecretStr
    # Límites de la dev/personal key (por host)
    requests_per_second: PositiveInt = 20
    requests_per_two_minutes: PositiveInt = 100
