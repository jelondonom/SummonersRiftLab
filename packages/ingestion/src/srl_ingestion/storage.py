"""Único sitio que escribe en `raw/` y `quarantine/` (ADR 0002 §3).

Todo se redacta antes de tocar disco y se escribe de forma atómica.
"""

import os
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from pydantic import JsonValue
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, dump_raw, raw_path, redact

from srl_ingestion.validation import Validation, validate

RAW = "raw"
QUARANTINE = "quarantine"
_SUFFIX = ".json.gz"


class StorageError(RuntimeError):
    """No se pudo escribir. El mensaje no lleva la ruta: incluiría el ID de la partida."""


class UnwritableDocumentError(RuntimeError):
    """Riot envió algo que no se puede guardar, p. ej. un carácter Unicode suelto (H-21)."""


def write_atomic(path: Path, blob: bytes) -> None:
    """Archivo `.tmp` en la misma carpeta y `os.replace`: nunca queda a medias."""
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with temporary.open("wb") as file:
            file.write(blob)
            file.flush()
            os.fsync(file.fileno())  # sin esto un apagón puede dejar un archivo vacío
        os.replace(temporary, path)
    except OSError as error:
        raise StorageError(f"no se pudo escribir en disco (errno {error.errno})") from None


def build_blob(
    kind: RawKind, platform: Platform, key: str, data: JsonValue, fetched_at: datetime
) -> bytes:
    """Sobre redactado y comprimido."""
    record = RawRecord[JsonValue](
        kind=kind, platform=platform, key=key, fetched_at=fetched_at, payload=redact(data)
    )
    return dump_raw(record)


class Storage:
    """Documentos crudos bajo `data_dir`. El archivo en disco es el checkpoint."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir

    def path(self, stage: str, kind: RawKind, platform: Platform, key: str) -> Path:
        return raw_path(self.data_dir / stage, kind, platform, key)

    def exists(self, kind: RawKind, platform: Platform, key: str) -> bool:
        """True si está en `raw/` o en `quarantine/`: no se vuelve a descargar."""
        return any(self.path(s, kind, platform, key).exists() for s in (RAW, QUARANTINE))

    def files(self, stage: str) -> Iterator[tuple[RawKind, Platform, str, Path]]:
        """`(kind, plataforma, clave, ruta)` de cada documento de una etapa."""
        for kind in RawKind:
            for platform in Platform:
                folder = self.data_dir / stage / kind.value / platform.value
                for path in sorted(folder.glob(f"*{_SUFFIX}")):
                    yield kind, platform, path.name.removesuffix(_SUFFIX), path

    def complete_matches(self) -> set[str]:
        """IDs con `match` y `timeline` en `raw/`."""
        found: dict[RawKind, set[str]] = {RawKind.MATCH: set(), RawKind.TIMELINE: set()}
        for kind, _, key, _path in self.files(RAW):
            if kind in found:
                found[kind].add(key)
        return found[RawKind.MATCH] & found[RawKind.TIMELINE]

    def save(
        self,
        kind: RawKind,
        platform: Platform,
        key: str,
        data: JsonValue,
        fetched_at: datetime,
    ) -> Validation:
        """Redacta, valida y escribe en `raw/`, o en `quarantine/` si no cumple el modelo."""
        try:
            blob = build_blob(kind, platform, key, data, fetched_at)
            result = validate(blob)
        except ValueError:  # `from None`: el error de origen cita el dato
            raise UnwritableDocumentError("el documento no se puede guardar") from None
        stage = QUARANTINE if result.quarantine else RAW
        write_atomic(self.path(stage, kind, platform, key), blob)
        return result

    def read(self, kind: RawKind, platform: Platform, key: str) -> Validation | None:
        """Vuelve a validar lo guardado en `raw/`. None si no está o no se puede leer."""
        try:
            return validate(self.path(RAW, kind, platform, key).read_bytes())
        except (OSError, ValueError):
            return None
