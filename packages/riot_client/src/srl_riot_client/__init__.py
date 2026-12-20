"""Cliente async de Riot API con rate limiting."""

from srl_riot_client.client import RiotClient, RiotPayload
from srl_riot_client.errors import (
    RiotAuthError,
    RiotError,
    RiotNotFoundError,
    RiotRateLimitError,
    RiotRequestError,
    RiotServerError,
    RiotTimeoutError,
    RiotUnavailableError,
)
from srl_riot_client.limiter import RateLimiter
from srl_riot_client.params import ApexTier, Division, RankedQueue, Tier
from srl_riot_client.routing import Platform, Region, platform_url, regional_url
from srl_riot_client.settings import RiotSettings

__version__ = "0.1.0"

__all__ = [
    "ApexTier",
    "Division",
    "Platform",
    "RankedQueue",
    "RateLimiter",
    "Region",
    "RiotAuthError",
    "RiotClient",
    "RiotError",
    "RiotNotFoundError",
    "RiotPayload",
    "RiotRateLimitError",
    "RiotRequestError",
    "RiotServerError",
    "RiotSettings",
    "RiotTimeoutError",
    "RiotUnavailableError",
    "Tier",
    "platform_url",
    "regional_url",
]
