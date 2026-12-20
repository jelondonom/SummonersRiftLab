"""Salida de la cuarentena sin red y sin key (ADR 0002 §6).

El crawler nunca vuelve a pedir lo que está en `quarantine/`: tras corregir un modelo,
esto lo devuelve a `raw/`.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from pydantic import JsonValue
from srl_schemas.raw import RawRecord, load_raw

from srl_ingestion.state import CrawlerState
from srl_ingestion.storage import QUARANTINE, RAW, Storage, build_blob, write_atomic
from srl_ingestion.validation import validate


@dataclass(frozen=True, slots=True)
class RevalidateReport:
    """Solo conteos: se puede pegar en un PR."""

    recovered: int  # archivos que salieron enteros de la cuarentena
    still_invalid: int  # archivos que siguen en cuarentena
    unreadable: int  # gzip o sobre dañado; no se tocan
    errors: Mapping[str, int]  # "missing info.participants.*.puuid" -> veces


def revalidate(data_dir: Path) -> RevalidateReport:
    """Pasa a `raw/` lo que ya cumple el modelo. No usa la red ni `RiotSettings`."""
    storage = Storage(data_dir)
    recovered = still_invalid = unreadable = 0
    errors: Counter[str] = Counter()
    with CrawlerState(data_dir):  # candado: no puede correr a la vez que el crawler
        for kind, platform, key, path in list(storage.files(QUARANTINE)):
            try:
                record = load_raw(path.read_bytes(), RawRecord[JsonValue])
                if (record.kind, record.platform, record.key) != (kind, platform, key):
                    raise ValueError("el sobre no coincide con la ruta")
            except (OSError, ValueError):
                unreadable += 1
                continue
            target = storage.path(RAW, kind, platform, key)
            if target.exists():  # no se sobrescribe: sobra la copia en cuarentena
                path.unlink()
                recovered += 1
                continue
            # Se redacta otra vez: REDACTED_KEYS pudo crecer. Se conserva `fetched_at`.
            blob = build_blob(kind, platform, key, record.payload, record.fetched_at)
            result = validate(blob)
            errors += result.errors
            if result.quarantine:
                write_atomic(path, blob)
                still_invalid += 1
            else:
                write_atomic(target, blob)  # primero en raw/, después se quita la copia
                path.unlink()
                recovered += 1
    return RevalidateReport(recovered, still_invalid, unreadable, dict(sorted(errors.items())))
