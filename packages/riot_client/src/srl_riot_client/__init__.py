"""Cliente async de Riot API con rate limiting."""

from srl_riot_client.routing import Platform, Region, platform_url, regional_url
from srl_riot_client.settings import RiotSettings

__version__ = "0.1.0"

__all__ = ["Platform", "Region", "RiotSettings", "platform_url", "regional_url"]
