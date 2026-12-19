"""Lectura y validación de la configuración."""

import pytest
from pydantic import ValidationError
from srl_api.config import Settings


def test_defaults_are_the_closed_ones() -> None:
    settings = Settings.from_env({})
    assert settings.environment == "production"
    assert settings.cors_origins == ()
    assert settings.allowed_hosts == ("localhost", "127.0.0.1")
    assert settings.log_level == "INFO"


def test_local_allows_the_local_web() -> None:
    assert Settings.from_env({"SRL_API_ENV": "local"}).cors_origins == ("http://localhost:3000",)


def test_reads_lists_and_log_level() -> None:
    settings = Settings.from_env(
        {
            "SRL_API_CORS_ORIGINS": "https://a.example.com, https://b.example.com:8443",
            "SRL_API_ALLOWED_HOSTS": "api.example.com",
            "SRL_API_LOG_LEVEL": "debug",
        }
    )
    assert settings.cors_origins == ("https://a.example.com", "https://b.example.com:8443")
    assert settings.allowed_hosts == ("api.example.com",)
    assert settings.log_level == "DEBUG"


@pytest.mark.parametrize(
    "env",
    [
        {"SRL_API_CORS_ORIGINS": "*"},
        {"SRL_API_CORS_ORIGINS": "https://*.example.com"},
        {"SRL_API_CORS_ORIGINS": "https://a.example.com/"},
        {"SRL_API_CORS_ORIGINS": "https://user@a.example.com"},
        {"SRL_API_CORS_ORIGINS": "a.example.com"},
        {"SRL_API_CORS_ORIGINS": "http://a.example.com"},  # http en producción
        {"SRL_API_ALLOWED_HOSTS": "*"},
        {"SRL_API_ALLOWED_HOSTS": ""},
        {"SRL_API_ENV": "prod"},
        {"SRL_API_LOG_LEVEL": "verbose"},
    ],
)
def test_rejects_unsafe_values(env: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Settings.from_env(env)
