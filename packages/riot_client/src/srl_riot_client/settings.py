"""Configuración: la API key se lee del entorno, nunca del código."""

import re

from pydantic import PositiveInt, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_KEY_FORMAT = re.compile(r"[A-Za-z0-9-]+")


class RiotSettings(BaseSettings):
    """Variables de entorno para Riot API."""

    # hide_input_in_errors: un error de validación no debe mostrar valores del .env
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    riot_api_key: SecretStr
    # Límites de la dev/personal key (por host)
    requests_per_second: PositiveInt = 20
    requests_per_two_minutes: PositiveInt = 100

    @field_validator("riot_api_key")
    @classmethod
    def _check_key_format(cls, key: SecretStr) -> SecretStr:
        """Una key mal copiada falla aquí y no como un fallo de red (H-17).

        El mensaje nunca incluye el valor.
        """
        value = key.get_secret_value().strip()
        if not _KEY_FORMAT.fullmatch(value):
            raise ValueError("RIOT_API_KEY solo admite letras, números y guiones")
        return SecretStr(value)
