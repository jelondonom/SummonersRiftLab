"""Enrutamiento de Riot API: plataforma (servidor) -> host regional."""

from enum import StrEnum

from srl_schemas.platform import Platform

__all__ = ["Platform", "Region", "platform_url", "regional_url"]


class Region(StrEnum):
    """Hosts regionales (match-v5, account-v1)."""

    AMERICAS = "americas"


# LAN y LAS comparten host regional -> comparten límite en match-v5
PLATFORM_TO_REGION: dict[Platform, Region] = {
    Platform.LAN: Region.AMERICAS,
    Platform.LAS: Region.AMERICAS,
}


def platform_url(platform: Platform) -> str:
    """URL base para endpoints por plataforma (league-v4, summoner-v4)."""
    return f"https://{platform.value}.api.riotgames.com"


def regional_url(platform: Platform) -> str:
    """URL base para endpoints regionales (match-v5)."""
    return f"https://{PLATFORM_TO_REGION[platform].value}.api.riotgames.com"
