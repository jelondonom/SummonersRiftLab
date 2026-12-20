"""Contrato de la API pública (ADR 0004).

`srl_ml` publica con estos modelos y `srl_api` responde con ellos, sin transformar.
Solo agregados: ningún modelo lleva jugador ni partida, y `extra="forbid"` impide colarlos.
"""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

MIN_GAMES = 100  # partidas por segmento publicado
MIN_PLAYERS = 30  # jugadores distintos por segmento publicado
MIN_GAMES_PER_POINT = 50  # partidas que siguen vivas en ese minuto

PatchLabel = Annotated[str, Field(pattern=r"^\d{1,2}\.\d{1,2}$", examples=["16.24"])]


class ApiModel(BaseModel):
    """Base de la API. Un campo de más es un error: evita publicar algo por descuido."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Role(StrEnum):
    """Rol asignado por Riot."""

    TOP = "TOP"
    JUNGLE = "JUNGLE"
    MIDDLE = "MIDDLE"
    BOTTOM = "BOTTOM"
    UTILITY = "UTILITY"


class TierBand(StrEnum):
    """Tier oficial de Riot, agrupado. ALL incluye a quien no tiene tier conocido."""

    ALL = "all"
    EMERALD = "emerald"
    DIAMOND = "diamond"
    MASTER_PLUS = "master_plus"


class PlatformFilter(StrEnum):
    """Servidor, o los dos juntos."""

    ALL = "all"
    LAN = "la1"
    LAS = "la2"


class Metric(StrEnum):
    """Valores acumulados hasta ese minuto."""

    GOLD = "gold"
    CS = "cs"
    XP = "xp"
    DAMAGE = "damage"


class Segment(ApiModel):
    """A qué grupo de partidas corresponde un dato."""

    patch: PatchLabel
    role: Role
    tier: TierBand = TierBand.ALL
    platform: PlatformFilter = PlatformFilter.ALL


class Sample(ApiModel):
    """Tamaño de la muestra. Por debajo del mínimo, el dato no se publica."""

    games: int = Field(ge=MIN_GAMES)
    players: int = Field(ge=MIN_PLAYERS)


class SegmentInfo(ApiModel):
    """Segmento disponible y su muestra."""

    segment: Segment
    sample: Sample


class Champion(ApiModel):
    """Fila de la lista de campeones."""

    champion_id: int
    key: str  # id de Data Dragon, sirve para la imagen
    name: str
    roles: list[Role]  # solo roles con muestra suficiente


class ChampionList(ApiModel):
    """Campeones de un parche."""

    patch: PatchLabel
    champions: list[Champion]


class ChampionDetail(ApiModel):
    """Ficha: la web solo ofrece los segmentos de esta lista."""

    patch: PatchLabel
    champion: Champion
    segments: list[SegmentInfo]


class CurvePoint(ApiModel):
    """Percentiles de un minuto."""

    minute: int = Field(ge=0)
    games: int = Field(ge=MIN_GAMES_PER_POINT)
    p10: float
    p25: float
    p50: float
    p75: float
    p90: float


class Curve(ApiModel):
    """Curva de un campeón y, para comparar, la de todos los campeones de ese rol."""

    champion_id: int
    segment: Segment
    metric: Metric
    sample: Sample
    points: list[CurvePoint] = Field(min_length=1)
    baseline: list[CurvePoint] = Field(min_length=1)


class Spike(ApiModel):
    """Asociación observada, no causa. `delta` es el cambio en probabilidad de victoria."""

    kind: Literal["item", "level"]
    ref_id: int  # id del ítem o número de nivel
    label: str
    median_minute: float = Field(ge=0)
    delta: float = Field(ge=-1, le=1)
    ci_low: float = Field(ge=-1, le=1)  # intervalo del 95 %
    ci_high: float = Field(ge=-1, le=1)
    sample: Sample


class SpikeList(ApiModel):
    """Ordenada por `median_minute`, nunca por `delta`: no es un ranking."""

    champion_id: int
    segment: Segment
    spikes: list[Spike]


class Release(ApiModel):
    """Una publicación de datos de un parche."""

    patch: PatchLabel
    release_id: str = Field(pattern=r"^[a-z0-9-]{8,40}$")
    generated_at: AwareDatetime
    games: int = Field(ge=0)


class Meta(ApiModel):
    """Qué hay publicado y los mínimos vigentes."""

    latest_patch: PatchLabel
    releases: list[Release]  # del más nuevo al más antiguo
    min_games: int = MIN_GAMES
    min_players: int = MIN_PLAYERS


class ErrorCode(StrEnum):
    """Códigos de error de la API."""

    INVALID_REQUEST = "invalid_request"  # 422
    PATCH_NOT_FOUND = "patch_not_found"  # 404
    CHAMPION_NOT_FOUND = "champion_not_found"  # 404
    SEGMENT_NOT_AVAILABLE = "segment_not_available"  # 404
    RATE_LIMITED = "rate_limited"  # 429
    NOT_READY = "not_ready"  # 503, aún no hay ninguna publicación
    INTERNAL = "internal"  # 500


class ApiError(ApiModel):
    """Único formato de error. `message` es para desarrolladores, sin detalles internos."""

    code: ErrorCode
    message: str
    request_id: str
