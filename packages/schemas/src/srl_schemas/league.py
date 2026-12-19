"""league-v4: solo lo necesario para etiquetar el elo.

No se modelan puntos de liga, victorias ni derrotas: el tier oficial solo sirve para
segmentar curvas, nunca para armar un ranking propio.
"""

from srl_schemas.base import RiotModel


class LeagueEntry(RiotModel):
    """Un jugador de league-v4 `entries` (Iron a Diamond). El payload es una lista."""

    puuid: str
    queue_type: str
    tier: str
    rank: str


class ApexLeagueItem(RiotModel):
    """Un jugador dentro de una liga apex."""

    puuid: str


class ApexLeague(RiotModel):
    """Liga completa de Master, Grandmaster o Challenger."""

    tier: str
    queue: str
    entries: list[ApexLeagueItem]
