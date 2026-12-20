"""Valores que pedimos a Riot (ADR 0002 §4). No se usan fuera de la ingesta."""

from enum import StrEnum


class RankedQueue(StrEnum):
    """Colas ranked, con el nombre que usa league-v4."""

    SOLO = "RANKED_SOLO_5x5"
    FLEX = "RANKED_FLEX_SR"

    @property
    def queue_id(self) -> int:
        """Código de cola en match-v5."""
        return 420 if self is RankedQueue.SOLO else 440


class Tier(StrEnum):
    """Tiers con divisiones."""

    IRON = "IRON"
    BRONZE = "BRONZE"
    SILVER = "SILVER"
    GOLD = "GOLD"
    PLATINUM = "PLATINUM"
    EMERALD = "EMERALD"
    DIAMOND = "DIAMOND"


class ApexTier(StrEnum):
    """Tiers sin divisiones: se piden como liga completa."""

    MASTER = "MASTER"
    GRANDMASTER = "GRANDMASTER"
    CHALLENGER = "CHALLENGER"


class Division(StrEnum):
    """División dentro de un tier."""

    I = "I"  # noqa: E741  (es el nombre que usa Riot)
    II = "II"
    III = "III"
    IV = "IV"
