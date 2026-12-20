"""Cargador de publicaciones: `python -m srl_api.loader <carpeta>` (ADR 0004, sección 5).

Usa `DATABASE_WRITER_URL`, el usuario que escribe. Nunca `DATABASE_URL`, que es la de la API.
Valida todos los archivos antes de tocar la base y reemplaza el parche en una transacción.
Los datos sintéticos (`release_id` terminado en `-synthetic`) solo entran con `SRL_API_ENV=local`.
"""

import argparse
import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import create_engine, delete, insert
from sqlalchemy.exc import SQLAlchemyError
from srl_schemas.api import ChampionDetail, Curve, Release, Segment, SpikeList
from srl_schemas.patch import Patch

from srl_api.config import DATABASE_PREFIX
from srl_api.db import models

WRITER_VARIABLE = "DATABASE_WRITER_URL"
SYNTHETIC_SUFFIX = "-synthetic"
Rows = list[dict[str, Any]]


class LoadError(Exception):
    """La publicación no cumple el contrato. El mensaje no repite valores del archivo."""


@dataclass(frozen=True)
class Publication:
    """Una publicación ya validada, lista para insertar."""

    release: Release
    patch_id: int
    champions: Rows
    curves: Rows
    spikes: Rows


def _parse[Model: BaseModel](model: type[Model], text: str, where: str) -> Model:
    try:
        parsed = model.model_validate_json(text)
        # JSONB no admite NaN ni infinito: se guardarían como null.
        json.dumps(parsed.model_dump(), default=str, allow_nan=False)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(map(str, err['loc'])) or '-'}: {err['type']}"
            for err in exc.errors(include_input=False, include_url=False)[:5]
        )
        raise LoadError(f"{where}: {problems}") from None
    except ValueError:
        raise LoadError(f"{where}: número no finito") from None
    return parsed


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise LoadError(f"{path.name}: no se puede leer ({type(exc).__name__})") from None


def _read_lines[Model: BaseModel](model: type[Model], path: Path) -> list[tuple[str, Model]]:
    """Un documento por línea, junto con `archivo:línea` para los errores."""
    # Solo "\n" separa documentos: un nombre puede llevar otros separadores Unicode.
    return [
        (where, _parse(model, line, where))
        for number, line in enumerate(_read_text(path).split("\n"), start=1)
        if line.strip() and (where := f"{path.name}:{number}")
    ]


def _add_unique(seen: set[Any], key: object, where: str) -> None:
    if key in seen:
        raise LoadError(f"{where}: clave repetida")
    seen.add(key)


def read_publication(published_dir: Path) -> Publication:
    """Valida los cuatro archivos y la coherencia entre ellos."""
    release_file = published_dir / "release.json"
    if not release_file.is_file():
        raise LoadError("falta release.json: la publicación está incompleta")
    release = _parse(Release, _read_text(release_file), release_file.name)
    # Sin la variable se asume producción: datos inventados no llegan a la web pública.
    synthetic = release.release_id.endswith(SYNTHETIC_SUFFIX)
    if synthetic and os.environ.get("SRL_API_ENV") != "local":
        raise LoadError("release.json: datos sintéticos, solo se cargan con SRL_API_ENV=local")
    try:
        patch = Patch.from_game_version(release.patch)
    except ValueError:
        raise LoadError("release.json: patch no válido") from None
    if str(patch) != release.patch:
        raise LoadError("release.json: patch no está en forma canónica (16.5, no 16.05)")

    def same_patch(label: str, where: str) -> None:
        if label != release.patch:
            raise LoadError(f"{where}: parche distinto al de release.json")

    champions: Rows = []
    listed: dict[int, set[Segment]] = {}  # segmentos que ofrece cada ficha
    champion_ids: set[int] = set()
    for where, detail in _read_lines(ChampionDetail, published_dir / "champions.jsonl"):
        for label in (detail.patch, *(info.segment.patch for info in detail.segments)):
            same_patch(label, where)
        champion_id = detail.champion.champion_id
        _add_unique(champion_ids, champion_id, where)
        listed[champion_id] = {info.segment for info in detail.segments}
        champions.append(
            {
                "patch_id": patch.patch_id,
                "champion_id": champion_id,
                "doc": detail.model_dump(mode="json"),
            }
        )
    if not champions:
        raise LoadError("champions.jsonl: vacío, borraría el parche")

    def segment_row(item: Curve | SpikeList, where: str) -> dict[str, Any]:
        """Columnas comunes de curvas y spikes, con sus comprobaciones."""
        same_patch(item.segment.patch, where)
        if item.champion_id not in champion_ids:
            raise LoadError(f"{where}: campeón que no está en champions.jsonl")
        if item.segment not in listed[item.champion_id]:
            raise LoadError(f"{where}: segmento que no está en ChampionDetail.segments")
        return {
            "patch_id": patch.patch_id,
            "champion_id": item.champion_id,
            "role": item.segment.role.value,
            "tier": item.segment.tier.value,
            "platform": item.segment.platform.value,
            "doc": item.model_dump(mode="json"),
        }

    curves: Rows = []
    spikes: Rows = []
    seen: set[Any] = set()
    for where, curve in _read_lines(Curve, published_dir / "curves.jsonl"):
        row = segment_row(curve, where)
        _add_unique(seen, (curve.champion_id, curve.segment, curve.metric), where)
        curves.append(
            row
            | {
                "metric": curve.metric.value,
                "games": curve.sample.games,
                "players": curve.sample.players,
            }
        )
    for where, spike_list in _read_lines(SpikeList, published_dir / "spikes.jsonl"):
        row = segment_row(spike_list, where)
        _add_unique(seen, (spike_list.champion_id, spike_list.segment), where)
        spikes.append(row)

    return Publication(release, patch.patch_id, champions, curves, spikes)


def _write(publication: Publication, database_url: str) -> None:
    """Todo o nada: quien lea a la vez ve la publicación vieja o la nueva entera."""
    engine = create_engine(database_url, hide_parameters=True, connect_args={"connect_timeout": 5})
    release = publication.release
    try:
        with engine.begin() as connection:
            # Borrar la publicación arrastra campeones, curvas y spikes.
            connection.execute(
                delete(models.Release).where(models.Release.patch_id == publication.patch_id)
            )
            connection.execute(
                insert(models.Release),
                {
                    "patch_id": publication.patch_id,
                    "release_id": release.release_id,
                    "generated_at": release.generated_at,
                    "games": release.games,
                },
            )
            for table, rows in (
                (models.Champion, publication.champions),
                (models.Curve, publication.curves),
                (models.Spike, publication.spikes),
            ):
                if rows:
                    connection.execute(insert(table), rows)
    finally:
        engine.dispose()


def load_release(published_dir: Path, database_url: str) -> Release:
    """Valida todos los archivos y reemplaza el parche en una sola transacción."""
    publication = read_publication(published_dir)
    _write(publication, database_url)
    return publication.release


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m srl_api.loader", description="Carga una publicación en PostgreSQL."
    )
    parser.add_argument("published_dir", type=Path, help="p. ej. data/published/patch_id=1624")
    args = parser.parse_args(argv)

    # La URL lleva contraseña: por entorno, no como argumento.
    url = os.environ.get(WRITER_VARIABLE, "")
    if not url.startswith(DATABASE_PREFIX):
        raise SystemExit(
            f"Define {WRITER_VARIABLE} (usuario escritor) empezando por {DATABASE_PREFIX}"
        )
    try:
        release = load_release(args.published_dir, url)
    except LoadError as exc:
        raise SystemExit(f"Publicación rechazada: {exc}") from None
    except SQLAlchemyError as exc:
        raise SystemExit(f"Error de base de datos: {type(exc).__name__}") from None
    print(f"Cargado el parche {release.patch} ({release.release_id}).")


if __name__ == "__main__":
    main()
