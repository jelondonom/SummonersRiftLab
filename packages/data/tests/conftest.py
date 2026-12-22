"""Un `raw/` sintético por sesión y una forma de estropear un documento concreto."""

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue
from srl_data.testing import make_raw
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, dump_raw, load_raw, raw_path

# Una de LAN y una de LAS: basta para las reglas y cada reconstrucción valida solo dos particiones.
MATCHES = 2
# Para lo que necesita los tres parches.
FULL_MATCHES = 12


def _template(factory: pytest.TempPathFactory, matches: int) -> Path:
    folder = factory.mktemp(f"raw_{matches}")
    make_raw(folder, matches=matches, seed=5)
    return folder


@pytest.fixture(scope="session")
def raw_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _template(tmp_path_factory, MATCHES)


@pytest.fixture(scope="session")
def full_raw_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _template(tmp_path_factory, FULL_MATCHES)


@pytest.fixture
def data_dir(raw_template: Path, tmp_path: Path) -> Path:
    """Copia propia de `raw/` y `static/`, con dos partidas."""
    folder = tmp_path / "data"
    shutil.copytree(raw_template, folder)
    return folder


@pytest.fixture
def full_data_dir(full_raw_template: Path, tmp_path: Path) -> Path:
    """Como `data_dir`, con las dos plataformas en los tres parches."""
    folder = tmp_path / "full_data"
    shutil.copytree(full_raw_template, folder)
    return folder


@pytest.fixture
def first_match(data_dir: Path) -> str:
    """ID de una partida de LAN."""
    return min(p.name for p in (data_dir / "raw" / "match" / "la1").iterdir()).split(".")[0]


@pytest.fixture
def edit(data_dir: Path) -> Callable[[RawKind, str, Callable[[Any], None]], None]:
    """`edit(kind, key, cambio)`: reescribe el payload de un documento de LAN."""

    def apply(kind: RawKind, key: str, change: Callable[[Any], None]) -> None:
        path = raw_path(data_dir / "raw", kind, Platform.LAN, key)
        record = load_raw(path.read_bytes(), RawRecord[JsonValue])
        change(record.payload)
        path.write_bytes(dump_raw(record))

    return apply
