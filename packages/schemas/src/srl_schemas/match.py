"""match-v5, detalle de partida.

Sin valor por defecto: identidad, claves de unión y valores que nunca son 0. El resto
son contadores que Riot omite cuando están vacíos (ADR 0002).
"""

from pydantic import Field

from srl_schemas.base import RiotModel


class MatchMetadata(RiotModel):
    """Identidad de la partida."""

    match_id: str


class PerkStats(RiotModel):
    """Fragmentos de estadística elegidos."""

    offense: int = 0
    flex: int = 0
    defense: int = 0


class PerkStyleSelection(RiotModel):
    """Una runa elegida."""

    perk: int


class PerkStyle(RiotModel):
    """Un árbol de runas y las runas elegidas en él."""

    style: int
    description: str = ""  # primaryStyle o subStyle
    selections: list[PerkStyleSelection] = Field(default_factory=list)


class Perks(RiotModel):
    """Runas. ML las resta de `championStats` en el análisis de stacks."""

    stat_perks: PerkStats = Field(default_factory=PerkStats)
    styles: list[PerkStyle] = Field(default_factory=list)


class MatchParticipant(RiotModel):
    """Uno de los diez jugadores, con sus valores al final de la partida."""

    # Obligatorios
    participant_id: int  # 1..10, une con el timeline
    puuid: str = Field(repr=False)  # une con league-v4 para saber el elo
    team_id: int  # 100 o 200
    champion_id: int
    champion_name: str
    win: bool
    game_ended_in_early_surrender: bool  # marca los remakes
    time_played: int  # segundos
    champ_level: int
    # Riot los omite si están vacíos
    team_position: str = ""  # TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY o "" si no hay rol
    champ_experience: int = 0
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    gold_earned: int = 0
    total_minions_killed: int = 0
    neutral_minions_killed: int = 0
    total_damage_dealt_to_champions: int = 0
    item0: int = 0  # 0 = casilla vacía
    item1: int = 0
    item2: int = 0
    item3: int = 0
    item4: int = 0
    item5: int = 0
    item6: int = 0
    perks: Perks = Field(default_factory=Perks)


class MatchInfo(RiotModel):
    """Datos de la partida."""

    platform_id: str  # "LA1" / "LA2", en mayúsculas
    queue_id: int  # 420 o 440
    game_version: str  # de aquí sale el parche
    game_start_timestamp: int  # epoch en ms
    game_duration: int  # segundos
    end_of_game_result: str | None = None
    participants: list[MatchParticipant]


class Match(RiotModel):
    """Respuesta de `/lol/match/v5/matches/{matchId}`."""

    metadata: MatchMetadata
    info: MatchInfo
