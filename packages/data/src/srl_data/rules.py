"""Qué partidas se apartan y por qué (ADR 0003 §4).

`discarded` es normal (la partida no sirve); `invalid` es anormal (los datos están mal). El detalle
nunca lleva valores recibidos: pueden ser datos personales.
"""

from dataclasses import dataclass

from pydantic import BaseModel, ValidationError
from srl_schemas.match import (
    Match,
    MatchInfo,
    MatchMetadata,
    MatchParticipant,
    Perks,
    PerkStats,
    PerkStyle,
    PerkStyleSelection,
)
from srl_schemas.platform import Platform
from srl_schemas.raw import RawRecord
from srl_schemas.timeline import (
    ChampionStats,
    DamageStats,
    ParticipantFrame,
    Timeline,
    TimelineEvent,
    TimelineFrame,
    TimelineInfo,
    TimelineMetadata,
)

DISCARDED = "discarded"
INVALID = "invalid"
_PLAYERS = list(range(1, 11))
_LAST_TIMESTAMP_MS = 4_102_444_800_000  # año 2100

_MODELS: tuple[type[BaseModel], ...] = (
    *(RawRecord, Match, MatchInfo, MatchMetadata, MatchParticipant),
    *(Perks, PerkStats, PerkStyle, PerkStyleSelection),
    *(Timeline, TimelineInfo, TimelineMetadata, TimelineFrame, TimelineEvent),
    *(ParticipantFrame, ChampionStats, DamageStats),
)
_FIELD_NAMES = frozenset(
    name
    for model in _MODELS
    for attribute, field in model.model_fields.items()
    for name in (attribute, field.alias or attribute)
)


@dataclass(frozen=True, slots=True)
class Rejection:
    """Por qué se aparta una partida."""

    kind: str
    rule: str
    detail: str | None = None


def error_detail(error: ValueError) -> str:
    """Tipo y ruta del primer error. Los índices y claves desconocidas quedan como `*`."""
    if not isinstance(error, ValidationError):
        return "gzip ilegible"
    first = error.errors(include_input=False, include_url=False, include_context=False)[0]
    path = ".".join(str(part) if part in _FIELD_NAMES else "*" for part in first["loc"])
    return f"{first['type']} {path}".strip()


def match_rejection(match: Match, platform: Platform, key: str) -> Rejection | None:
    """Reglas que solo necesitan el detalle de la partida."""
    info = match.info
    prefix = platform.value.upper()
    if match.metadata.match_id != key or info.platform_id != prefix or not key.startswith(prefix):
        return Rejection(INVALID, "identificadores_incoherentes")
    if info.queue_id not in (420, 440):
        return Rejection(DISCARDED, "cola_no_ranked")
    if (info.end_of_game_result or "").startswith("Abort"):
        return Rejection(DISCARDED, "partida_abortada")
    if any(p.game_ended_in_early_surrender for p in info.participants):
        return Rejection(DISCARDED, "remake")
    if sorted(p.participant_id for p in info.participants) != _PLAYERS:
        return Rejection(INVALID, "participantes_distintos_de_10")
    if not 0 < info.game_start_timestamp < _LAST_TIMESTAMP_MS:
        return Rejection(INVALID, "fecha_imposible")
    return None


def timeline_rejection(timeline: Timeline, match_id: str) -> Rejection | None:
    """El timeline debe ser de la misma partida y traer a los diez en cada frame."""
    if timeline.metadata.match_id != match_id:
        return Rejection(INVALID, "identificadores_incoherentes")
    frames = timeline.info.frames
    if not frames or any(
        sorted(p.participant_id for p in (frame.participant_frames or {}).values()) != _PLAYERS
        for frame in frames
    ):
        return Rejection(INVALID, "frames_incompletos")
    return None
