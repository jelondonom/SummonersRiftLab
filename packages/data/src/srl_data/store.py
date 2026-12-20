"""Lectura de `clean/` y `features/` con DuckDB, y escritura de features (ADR 0003 §7)."""

import json
import logging
import re
import shutil
from collections.abc import Sequence
from pathlib import Path

import duckdb
import pandas as pd
import pandera.pandas as pa
import pyarrow
import pyarrow.parquet

from srl_data.layout import (
    MANIFEST_NAME,
    PARQUET_NAME,
    CleanTable,
    Stage,
    replace_path,
)
from srl_data.schemas import arrow_schema

logger = logging.getLogger(__name__)

_TABLE_NAME = re.compile(r"[a-z][a-z0-9_]*")


class CleanNotReadyError(RuntimeError):
    """`clean/` no existe o quedó a medias: hay que ejecutar `build_clean`."""


def read_build_id(data_dir: Path) -> str:
    """`build_id` del `clean/` actual."""
    manifest = data_dir / Stage.CLEAN.value / MANIFEST_NAME
    if not manifest.is_file():
        raise CleanNotReadyError(f"Falta {manifest}: ejecuta build_clean.")
    return str(json.loads(manifest.read_text(encoding="utf-8"))["build_id"])


def connect(data_dir: Path) -> duckdb.DuckDBPyConnection:
    """DuckDB en memoria con una vista por tabla: `clean.frames`, `features.<tabla>`."""
    build_id = read_build_id(data_dir)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.execute("CREATE SCHEMA clean")
    con.execute("CREATE SCHEMA features")

    for table in CleanTable:
        files = _parquet_files(data_dir / Stage.CLEAN.value / table.value)
        if files:
            _create_view(con, f"clean.{table.value}", files)
        else:
            _create_empty(con, table)

    features = data_dir / Stage.FEATURES.value
    for folder in sorted(features.iterdir()) if features.is_dir() else []:
        manifest = folder / MANIFEST_NAME
        files = _parquet_files(folder)
        if not _TABLE_NAME.fullmatch(folder.name) or not manifest.is_file() or not files:
            continue
        if json.loads(manifest.read_text(encoding="utf-8"))["build_id"] != build_id:
            logger.warning("features.%s está obsoleta: vuelve a calcularla.", folder.name)
            continue
        _create_view(con, f"features.{folder.name}", files)
    return con


def write_features(
    data_dir: Path, table: str, frame: pd.DataFrame, schema: pa.DataFrameSchema
) -> None:
    """Valida y reemplaza la tabla entera. `frame` trae `platform` y `patch_id`."""
    if not _TABLE_NAME.fullmatch(table):
        raise ValueError("nombre de tabla no válido: minúsculas, dígitos y _")
    if not {"platform", "patch_id"} <= set(frame.columns):
        raise ValueError("faltan las columnas platform y patch_id")
    if frame[["platform", "patch_id"]].isna().to_numpy().any():
        raise ValueError("platform y patch_id no pueden ser nulos")  # groupby las perdería
    build_id = read_build_id(data_dir)
    valid = schema.validate(frame)

    root = data_dir / Stage.FEATURES.value
    target, new, old = root / table, root / f"{table}.new", root / f"{table}.old"
    for leftover in (new, old):
        if leftover.exists():
            shutil.rmtree(leftover)
    new.mkdir(parents=True)
    for (platform, patch_id), part in valid.groupby(["platform", "patch_id"], sort=True):
        if not _TABLE_NAME.fullmatch(str(platform)):
            raise ValueError("valor de platform no válido")
        folder = new / f"platform={platform}" / f"patch_id={int(str(patch_id))}"
        folder.mkdir(parents=True)
        rows = part.drop(columns=["platform", "patch_id"])
        pyarrow.parquet.write_table(
            pyarrow.Table.from_pandas(rows, preserve_index=False),
            folder / PARQUET_NAME,
            compression="zstd",
        )
    (new / MANIFEST_NAME).write_text(json.dumps({"build_id": build_id}), encoding="utf-8")

    # Se aparta la tabla vieja antes de poner la nueva: si está abierta, no se pierde nada.
    if target.exists():
        replace_path(target, old)
    replace_path(new, target)
    if old.exists():
        shutil.rmtree(old)


def _parquet_files(folder: Path) -> list[Path]:
    return sorted(folder.rglob(PARQUET_NAME)) if folder.is_dir() else []


def _literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _create_view(con: duckdb.DuckDBPyConnection, name: str, files: Sequence[Path]) -> None:
    # `name` sale de un enum o de `_TABLE_NAME`; las rutas van escapadas.
    paths = ", ".join(_literal(path.as_posix()) for path in files)
    types = ["'patch_id': BIGINT"]
    if any(part.startswith("platform=") for part in files[0].parts):
        types.append("'platform': VARCHAR")
    con.execute(
        f"CREATE VIEW {name} AS SELECT * FROM read_parquet([{paths}], "  # noqa: S608
        f"hive_partitioning = true, hive_types = {{{', '.join(types)}}})"
    )


def _create_empty(con: duckdb.DuckDBPyConnection, table: CleanTable) -> None:
    """Tabla vacía con las columnas correctas, para que las consultas no fallen."""
    schema = arrow_schema(table)
    if table not in (CleanTable.CHAMPIONS, CleanTable.ITEMS):
        schema = schema.append(pyarrow.field("platform", pyarrow.string()))
    schema = schema.append(pyarrow.field("patch_id", pyarrow.int64()))
    con.register("empty_source", schema.empty_table())
    con.execute(f"CREATE TABLE clean.{table.value} AS SELECT * FROM empty_source")  # noqa: S608
    con.unregister("empty_source")
