"""Validación contra `srl_schemas` y descripción de errores sin datos personales.

Se valida siempre con `RawRecord[...]` (H-06). De un error solo salen el tipo y la ruta,
y en la ruta solo quedan nombres de campo conocidos: una clave de un mapa puede ser un dato.
"""

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, get_args, get_origin

from pydantic import BaseModel, JsonValue, ValidationError
from srl_schemas.league import ApexLeague, ApexLeagueItem, LeagueEntry
from srl_schemas.match import Match
from srl_schemas.raw import RawKind, RawRecord, load_raw
from srl_schemas.timeline import Timeline


def nested_model(annotation: Any) -> type[BaseModel] | None:
    """Modelo que hay dentro de `X`, `X | None`, `list[X]` o `dict[int, X]`."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    for arg in get_args(annotation):
        if found := nested_model(arg):
            return found
    return None


def is_map(annotation: Any) -> bool:
    """True si el campo es un diccionario (sus claves no son nombres de campo)."""
    return _has_origin(annotation, dict)


def is_many(annotation: Any) -> bool:
    """True si el campo es una lista o un diccionario."""
    return _has_origin(annotation, dict) or _has_origin(annotation, list)


def _has_origin(annotation: Any, origin: type) -> bool:
    return get_origin(annotation) is origin or any(
        get_origin(arg) is origin for arg in get_args(annotation)
    )


def _field_names(model: type[BaseModel]) -> Iterator[str]:
    for name, info in model.model_fields.items():
        yield name
        yield info.alias or name
        if child := nested_model(info.annotation):
            yield from _field_names(child)


_KNOWN_NAMES: frozenset[str] = frozenset(
    name
    for model in (Match, Timeline, ApexLeague, LeagueEntry, RawRecord[JsonValue])
    for name in _field_names(model)
)


def describe_errors(error: ValidationError) -> Counter[str]:
    """`"missing info.participants.*.puuid" -> veces`. Nunca el valor recibido."""
    counts: Counter[str] = Counter()
    for item in error.errors(include_url=False, include_context=False, include_input=False):
        parts = [p if isinstance(p, str) and p in _KNOWN_NAMES else "*" for p in item["loc"]]
        if parts[:1] == ["payload"] and len(parts) > 1:
            parts = parts[1:]
        counts[f"{item['type']} {'.'.join(parts)}"] += 1
    return counts


@dataclass(slots=True)
class Validation:
    """Resultado de validar un documento."""

    quarantine: bool = False  # el documento no va a raw/
    failed: bool = False  # cuenta para el corte por cambio de formato
    errors: Counter[str] = field(default_factory=Counter)
    puuids: list[str] = field(default_factory=list)  # solo league: entradas válidas
    items: int = 0  # solo league: entradas recibidas
    invalid: int = 0  # solo league: entradas que no validaron


def _rejected(error: ValidationError) -> Validation:
    return Validation(quarantine=True, failed=True, errors=describe_errors(error))


def _check_entries(
    record: RawRecord[JsonValue],
    entries: list[JsonValue],
    model: type[LeagueEntry | ApexLeagueItem],
) -> Validation:
    """Valida entrada por entrada: una mala no arrastra a las demás de su página."""
    result = Validation(items=len(entries))
    envelope = record.model_dump(exclude={"payload"})
    wrapper: type[RawRecord[Any]] = RawRecord[model]  # type: ignore[valid-type]
    for entry in entries:
        try:
            valid = wrapper.model_validate({**envelope, "payload": entry})
        except ValidationError as error:
            result.errors += describe_errors(error)
            result.invalid += 1
        else:
            result.puuids.append(valid.payload.puuid)
    result.failed = bool(entries) and not result.puuids
    return result


def validate(blob: bytes) -> Validation:
    """Valida un sobre ya serializado, tal como lo leerá `srl_data`.

    ValueError (no ValidationError) si el gzip o el sobre están dañados.
    """
    record = load_raw(blob, RawRecord[JsonValue])
    payload = record.payload
    try:
        if record.kind is RawKind.MATCH:
            load_raw(blob, RawRecord[Match])
        elif record.kind is RawKind.TIMELINE:
            load_raw(blob, RawRecord[Timeline])
        elif record.kind is RawKind.LEAGUE_ENTRIES:
            if not isinstance(payload, list):
                load_raw(blob, RawRecord[list[LeagueEntry]])  # falla y describe el error
            else:
                return _check_entries(record, payload, LeagueEntry)
        else:
            entries = payload.get("entries") if isinstance(payload, dict) else None
            if not isinstance(payload, dict) or not isinstance(entries, list):
                load_raw(blob, RawRecord[ApexLeague])
            else:
                # La cabecera de la liga se valida aparte de sus entradas
                RawRecord[ApexLeague].model_validate(
                    {**record.model_dump(), "payload": {**payload, "entries": []}}
                )
                return _check_entries(record, entries, ApexLeagueItem)
    except ValidationError as error:
        return _rejected(error)
    return Validation()
