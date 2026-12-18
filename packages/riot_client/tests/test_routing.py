"""Tests de enrutamiento y configuración."""

import pytest
from srl_riot_client import Platform, RiotSettings, platform_url, regional_url


def test_lan_las_share_americas() -> None:
    # Ambos servidores deben ir al mismo host regional
    assert regional_url(Platform.LAN) == regional_url(Platform.LAS)
    assert regional_url(Platform.LAN) == "https://americas.api.riotgames.com"


def test_platform_urls() -> None:
    assert platform_url(Platform.LAN) == "https://la1.api.riotgames.com"
    assert platform_url(Platform.LAS) == "https://la2.api.riotgames.com"


def test_api_key_is_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RIOT_API_KEY", "RGAPI-test")
    settings = RiotSettings(_env_file=None)  # type: ignore[call-arg]
    # La key no debe aparecer al imprimir la configuración
    assert "RGAPI-test" not in repr(settings)
    assert settings.riot_api_key.get_secret_value() == "RGAPI-test"
