"""Dónde vive cada tabla dentro de `data_dir` (ADR 0003 §1)."""

import os
from enum import StrEnum
from pathlib import Path

from srl_schemas.platform import Platform

PARQUET_NAME = "data.parquet"
MANIFEST_NAME = "_build.json"


class Stage(StrEnum):
    """Etapas en Parquet."""

    CLEAN = "clean"
    FEATURES = "features"


class CleanTable(StrEnum):
    """Tablas de `clean/`."""

    MATCHES = "matches"
    PARTICIPANTS = "participants"
    FRAMES = "frames"
    EVENTS = "events"
    CHAMPIONS = "champions"
    ITEMS = "items"


class FileInUseError(RuntimeError):
    """Otro programa tiene abierto un archivo que hay que reemplazar (pasa en Windows)."""


def partition_path(
    data_dir: Path, stage: Stage, table: str, patch_id: int, platform: Platform | None = None
) -> Path:
    """Ruta de `data.parquet`. Sin `platform` para `champions` e `items`."""
    folder = data_dir / stage.value / table
    if platform is not None:
        folder /= f"platform={platform.value}"
    return folder / f"patch_id={patch_id}" / PARQUET_NAME


def replace_path(source: Path, target: Path) -> None:
    """`os.replace` con un mensaje útil cuando el destino está abierto."""
    try:
        os.replace(source, target)
    except PermissionError:
        raise FileInUseError(
            f"No se puede reemplazar {target}: ciérralo (¿un notebook abierto?) y repite."
        ) from None
