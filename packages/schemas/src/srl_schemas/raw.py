"""Sobre del dato crudo: la entrega de `ingestion` a `data` (ADR 0002 §3).

Funciones puras, sin disco ni red. `srl_ingestion` escribe los bytes y `srl_data` los lee.
`root` es siempre `<data_dir>/raw` o `<data_dir>/quarantine`.
"""

import gzip
import re
import zlib
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

from srl_schemas.platform import Platform

REDACTED_KEYS: frozenset[str] = frozenset(
    {
        # Identidad: nos basta el PUUID
        "gameName",
        "tagLine",
        "riotIdGameName",
        "riotIdName",
        "riotIdTagline",
        "summonerId",
        "summonerName",
        "summonerLevel",
        "profileIcon",
        # Conducta de un jugador: fuera del alcance del producto
        "PlayerBehavior",
        "causedGameEndFromIGNBSurrender",
        "wasPremadeWithIGNBGameEndCauser",
        "wasPremadeWithSevereTransgressor",
        "wasSevereTransgressor",
        # Resultados de liga: sin ellos no hay base para un ranking propio
        "leaguePoints",
        "wins",
        "losses",
    }
)

_SAFE_KEY = re.compile(r"[A-Za-z0-9_-]+")


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


# Exige zona horaria y la convierte a UTC: así las fechas se comparan y agrupan sin sorpresas.
UtcDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]


class RawKind(StrEnum):
    """Tipo de respuesta guardada. También es el nombre de su carpeta."""

    LEAGUE_ENTRIES = "league_entries"  # payload: list[LeagueEntry]
    LEAGUE_APEX = "league_apex"  # payload: ApexLeague
    MATCH = "match"  # payload: Match
    TIMELINE = "timeline"  # payload: Timeline


class RawRecord[PayloadT](BaseModel):
    """Sobre que envuelve cada respuesta de Riot."""

    # Manda la configuración del modelo exterior: sin esto, el error mostraría el payload.
    model_config = ConfigDict(hide_input_in_errors=True)

    version: Literal[1] = 1
    kind: RawKind
    platform: Platform
    key: str
    fetched_at: UtcDatetime
    payload: PayloadT = Field(repr=False)  # puede llevar PUUID


def redact(payload: JsonValue) -> JsonValue:
    """Copia sin las claves de `REDACTED_KEYS`, a cualquier profundidad."""
    if isinstance(payload, dict):
        return {k: redact(v) for k, v in payload.items() if k not in REDACTED_KEYS}
    if isinstance(payload, list):
        return [redact(item) for item in payload]
    return payload


def raw_path(root: Path, kind: RawKind, platform: Platform, key: str) -> Path:
    """`root/kind/platform/key.json.gz`. ValueError si `key` no cumple `[A-Za-z0-9_-]+`."""
    if _SAFE_KEY.fullmatch(key) is None:
        raise ValueError("clave no válida: solo se admite [A-Za-z0-9_-]+")
    return root / kind.value / platform.value / f"{key}.json.gz"


def dump_raw(record: RawRecord[JsonValue]) -> bytes:
    """JSON UTF-8 comprimido con gzip. No redacta: hay que llamar antes a `redact`."""
    # mtime=0: el mismo registro produce siempre los mismos bytes.
    return gzip.compress(record.model_dump_json().encode("utf-8"), mtime=0)


def load_raw[RecordT: BaseModel](blob: bytes, record_type: type[RecordT]) -> RecordT:
    """Uso: `load_raw(blob, RawRecord[Match])`.

    ValueError si el gzip está corrupto; ValidationError (subclase de ValueError) si el
    contenido no cumple el modelo.
    """
    try:
        data = gzip.decompress(blob)
    except (OSError, EOFError, zlib.error):
        raise ValueError("gzip ilegible") from None
    return record_type.model_validate_json(data)
