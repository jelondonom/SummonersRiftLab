"""`verify_raw`: la prueba de "20k sin duplicados" (ADR 0002 §6).

No se fía del crawler: relee los archivos y cuenta por contenido, no por nombre.
"""

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, JsonValue
from srl_schemas.league import ApexLeague, LeagueEntry
from srl_schemas.match import Match
from srl_schemas.patch import Patch
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, load_raw
from srl_schemas.timeline import Timeline

from srl_ingestion.storage import QUARANTINE, RAW, Storage
from srl_ingestion.validation import is_many, is_map, nested_model, validate

_MODELS: dict[RawKind, type[BaseModel]] = {
    RawKind.MATCH: Match,
    RawKind.TIMELINE: Timeline,
    RawKind.LEAGUE_APEX: ApexLeague,
    RawKind.LEAGUE_ENTRIES: LeagueEntry,  # cada elemento de la página
}
# Un nombre de campo. Lo demás (p. ej. una clave que es un PUUID) se oculta.
_FIELD_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")


@dataclass(frozen=True, slots=True)
class IngestReport:
    """Conteos, sin PUUID ni IDs de partida.

    `unmodeled_keys` son nombres que envía Riot: una persona los lee antes de pegar el
    informe en un sitio público (H-18).
    """

    complete_matches: int  # con match y timeline legibles
    distinct_match_ids: int  # valores distintos de metadata.matchId entre las completas
    id_mismatches: int  # nombre, carpeta, sobre, matchId y platformId no coinciden entre sí
    incomplete_matches: int  # falta match o timeline
    unreadable_files: int  # gzip corrupto o documento que no cumple el modelo
    invalid_league_entries: int  # entradas de league que no validan, en páginas legibles
    quarantined_files: int
    remakes: int  # incluidos en complete_matches
    by_segment: Mapping[str, int]  # "LA1|420|16.24" -> partidas
    fields_never_seen: tuple[str, ...]  # contadores modelados que Riot nunca envió
    unmodeled_keys: tuple[str, ...]  # claves de Riot sin modelo; solo nombres, nunca valores


def _counters(model: type[BaseModel], prefix: str) -> set[str]:
    """Rutas de los contadores (`int = 0`) de un modelo."""
    paths: set[str] = set()
    for name, info in model.model_fields.items():
        path = f"{prefix}{info.alias or name}"
        if child := nested_model(info.annotation):
            paths |= _counters(child, f"{path}.*." if is_many(info.annotation) else f"{path}.")
        elif info.annotation is int and info.default == 0:
            paths.add(path)
    return paths


def _unmodeled(value: JsonValue, path: str, found: set[str]) -> None:
    """Anota los nombres de un subárbol sin modelo."""
    if isinstance(value, dict):
        for key, child in value.items():
            name = key if _FIELD_NAME.fullmatch(key) else "*"
            found.add(f"{path}.{name}")
            _unmodeled(child, f"{path}.{name}", found)
    elif isinstance(value, list):
        for item in value:
            _unmodeled(item, f"{path}.*", found)


def _walk(
    data: JsonValue, model: type[BaseModel], prefix: str, seen: set[str], unknown: set[str]
) -> None:
    """Compara el JSON crudo con el modelo: campos vistos y claves sin modelar."""
    if not isinstance(data, dict):
        return
    fields = {info.alias or name: info for name, info in model.model_fields.items()}
    for key, value in data.items():
        info = fields.get(key)
        if info is None:
            name = key if _FIELD_NAME.fullmatch(key) else "*"
            unknown.add(f"{prefix}{name}")
            _unmodeled(value, f"{prefix}{name}", unknown)
            continue
        path = f"{prefix}{key}"
        seen.add(path)
        child = nested_model(info.annotation)
        if child is None:
            continue
        if is_map(info.annotation) and isinstance(value, dict):
            for item in value.values():
                _walk(item, child, f"{path}.*.", seen, unknown)
        elif isinstance(value, list):
            for item in value:
                _walk(item, child, f"{path}.*.", seen, unknown)
        else:
            _walk(value, child, f"{path}.", seen, unknown)


def _segment(match: Match, platform: Platform) -> str:
    """La plataforma sale de la carpeta: `platformId` es texto libre de Riot."""
    try:
        patch = str(Patch.from_game_version(match.info.game_version))
    except ValueError:
        patch = "?"
    return f"{platform.value.upper()}|{match.info.queue_id}|{patch}"


def _is_consistent(
    record: RawRecord[JsonValue], doc: Match | Timeline, platform: Platform, key: str
) -> bool:
    """Carpeta, nombre, sobre, matchId, prefijo y platformId dicen lo mismo."""
    expected = platform.value.upper()
    return (
        record.platform is platform
        and record.key == key
        and doc.metadata.match_id == key
        and key.startswith(f"{expected}_")
        and (not isinstance(doc, Match) or doc.info.platform_id == expected)
    )


def verify_raw(data_dir: Path) -> IngestReport:
    """Recorre raw/ y cuenta quarantine/, en solo lectura. No usa la red ni el SQLite."""
    storage = Storage(data_dir)
    unreadable = mismatches = invalid_entries = 0
    seen: set[str] = set()
    unknown: set[str] = set()
    kinds_read: set[RawKind] = set()
    present: set[tuple[Platform, str]] = set()  # partidas con algún archivo
    matches: dict[tuple[Platform, str], tuple[str, str, bool]] = {}  # matchId, segmento, remake
    timelines: set[tuple[Platform, str]] = set()

    for kind, platform, key, path in storage.files(RAW):
        is_match_data = kind in (RawKind.MATCH, RawKind.TIMELINE)
        if is_match_data:
            present.add((platform, key))
        try:
            blob = path.read_bytes()
            record = load_raw(blob, RawRecord[JsonValue])
            check = validate(blob)
            if record.kind is not kind or check.quarantine:
                raise ValueError("no cumple el modelo")
        except (OSError, ValueError):
            unreadable += 1
            continue
        invalid_entries += check.invalid
        kinds_read.add(kind)
        model, prefix = _MODELS[kind], f"{kind.value}:"
        if kind is RawKind.LEAGUE_ENTRIES and isinstance(record.payload, list):
            for entry in record.payload:
                _walk(entry, model, f"{prefix}*.", seen, unknown)
        else:
            _walk(record.payload, model, prefix, seen, unknown)
        if not is_match_data:
            continue
        doc: Match | Timeline
        if kind is RawKind.MATCH:
            match = load_raw(blob, RawRecord[Match]).payload
            matches[platform, key] = (
                match.metadata.match_id,
                _segment(match, platform),
                any(p.game_ended_in_early_surrender for p in match.info.participants),
            )
            doc = match
        else:
            doc = load_raw(blob, RawRecord[Timeline]).payload
            timelines.add((platform, key))
        if not _is_consistent(record, doc, platform, key):
            mismatches += 1

    complete = [matches[item] for item in matches if item in timelines]
    expected = {
        path
        for kind in kinds_read
        for path in _counters(
            _MODELS[kind],
            f"{kind.value}:*." if kind is RawKind.LEAGUE_ENTRIES else f"{kind.value}:",
        )
    }
    segments = Counter(segment for _, segment, _ in complete)
    return IngestReport(
        complete_matches=len(complete),
        distinct_match_ids=len({match_id for match_id, _, _ in complete}),
        id_mismatches=mismatches,
        incomplete_matches=len(present) - len(complete),
        unreadable_files=unreadable,
        invalid_league_entries=invalid_entries,
        quarantined_files=sum(1 for _ in storage.files(QUARANTINE)),
        remakes=sum(remake for _, _, remake in complete),
        by_segment=dict(sorted(segments.items())),
        fields_never_seen=tuple(sorted(expected - seen)),
        unmodeled_keys=tuple(sorted(unknown)),
    )
