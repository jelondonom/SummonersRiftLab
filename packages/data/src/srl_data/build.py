"""`raw/` + `static/` -> `clean/` en Parquet (ADR 0003).

`clean/` es función pura de `raw/`: se rehace entero cada vez. `_build.json` se borra al empezar y
se escribe al final, así que nadie lee un `clean/` a medias.
"""

import json
import logging
import uuid
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import pandas as pd
import pandera.errors
import pyarrow
import pyarrow.parquet
from srl_schemas.match import Match
from srl_schemas.patch import Patch
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, load_raw, raw_path
from srl_schemas.timeline import Timeline

from srl_data.elo import TierIndex, load_tiers
from srl_data.layout import (
    MANIFEST_NAME,
    PARQUET_NAME,
    CleanTable,
    Stage,
    partition_path,
    replace_path,
)
from srl_data.players import load_or_create_salt, player_key
from srl_data.rows import (
    Row,
    event_rows,
    frame_rows,
    match_row,
    participant_rows,
    started_at,
)
from srl_data.rules import (
    DISCARDED,
    INVALID,
    Rejection,
    error_detail,
    match_rejection,
    timeline_rejection,
)
from srl_data.schemas import arrow_schema, pandera_schema, to_arrow, to_frame
from srl_data.static import champion_rows, item_rows, static_folder

logger = logging.getLogger(__name__)

MAX_INVALID_RATIO = 0.01
BATCH_MATCHES = 500
_MATCH_TABLES = (
    CleanTable.MATCHES,
    CleanTable.PARTICIPANTS,
    CleanTable.FRAMES,
    CleanTable.EVENTS,
)


class BuildError(RuntimeError):
    """El `clean/` no se puede publicar. El mensaje solo lleva conteos y nombres de archivo."""


@dataclass(frozen=True, slots=True)
class BuildReport:
    """Solo conteos: se puede pegar en un PR."""

    build_id: str
    matches_read: int
    matches_kept: int
    discarded: Mapping[str, int]  # regla -> partidas
    invalid: Mapping[str, int]  # regla -> partidas
    rows: Mapping[str, int]  # tabla -> filas


@dataclass(frozen=True, slots=True)
class _Candidate:
    """Partida que pasó las reglas del detalle. No se guarda el modelo, para no llenar la RAM."""

    match_id: str
    platform: Platform
    patch: Patch


@dataclass(frozen=True, slots=True)
class _Rejected:
    match_id: str
    platform: Platform
    patch_id: int | None
    rejection: Rejection


def build_clean(
    data_dir: Path,
    *,
    max_invalid_ratio: float = MAX_INVALID_RATIO,
    batch_matches: int = BATCH_MATCHES,
) -> BuildReport:
    """Rehace `clean/` desde `raw/` y `static/`. Mismo crudo, mismo resultado.

    Falla si las partidas `invalid` superan `max_invalid_ratio`: es un error nuestro o un cambio
    de Riot.
    """
    clean = data_dir / Stage.CLEAN.value
    manifest = clean / MANIFEST_NAME
    manifest.unlink(missing_ok=True)

    candidates, rejected, read = _scan(data_dir)
    patch_ids = sorted({c.patch.patch_id for c in candidates})
    _require_static(data_dir, patch_ids)

    tiers = load_tiers(data_dir)
    salt = load_or_create_salt(data_dir)
    written: set[Path] = set()
    rows: Counter[str] = Counter({table.value: 0 for table in CleanTable})
    kept = 0

    partitions: dict[tuple[Platform, int], list[_Candidate]] = {}
    for candidate in candidates:
        partitions.setdefault((candidate.platform, candidate.patch.patch_id), []).append(candidate)

    for (platform, patch_id), members in sorted(partitions.items()):
        targets = {
            table: partition_path(data_dir, Stage.CLEAN, table.value, patch_id, platform)
            for table in _MATCH_TABLES
        }
        with _Writers(targets) as writers:
            for start in range(0, len(members), batch_matches):
                batch = members[start : start + batch_matches]
                frames, bad = _batch(data_dir, batch, tiers, salt)
                rejected.extend(bad)
                kept += len(frames[CleanTable.MATCHES])
                for table, frame in frames.items():
                    rows[table.value] += len(frame)
                    writers.write(table, frame)
        written.update(writers.written)

    for patch_id in patch_ids:
        for table, source in (
            (CleanTable.CHAMPIONS, champion_rows),
            (CleanTable.ITEMS, item_rows),
        ):
            frame = pandera_schema(table).validate(to_frame(table, source(data_dir, patch_id)))
            target = partition_path(data_dir, Stage.CLEAN, table.value, patch_id)
            with _Writers({table: target}) as writers:
                writers.write(table, frame)
            written.update(writers.written)
            rows[table.value] += len(frame)

    _remove_stale(clean, written)
    _write_rejected(data_dir, rejected)

    discarded = Counter(r.rejection.rule for r in rejected if r.rejection.kind == DISCARDED)
    invalid = Counter(r.rejection.rule for r in rejected if r.rejection.kind == INVALID)
    report = BuildReport(
        build_id=uuid.uuid4().hex[:12],
        matches_read=read,
        matches_kept=kept,
        discarded=dict(sorted(discarded.items())),
        invalid=dict(sorted(invalid.items())),
        rows=dict(rows),
    )
    if read and sum(invalid.values()) / read > max_invalid_ratio:
        raise BuildError(
            f"{sum(invalid.values())} de {read} partidas son inválidas {dict(invalid)}. "
            "Revisa rejected/clean.parquet."
        )

    clean.mkdir(parents=True, exist_ok=True)
    content = asdict(report) | {"built_at": datetime.now(UTC).isoformat()}
    manifest.write_text(json.dumps(content, indent=2), encoding="utf-8")
    logger.info("clean/: %d de %d partidas.", kept, read)
    return report


def _ids(data_dir: Path, kind: RawKind, platform: Platform) -> set[str]:
    folder = data_dir / "raw" / kind.value / platform.value
    return {path.name.removesuffix(".json.gz") for path in folder.glob("*.json.gz")}


def _scan(data_dir: Path) -> tuple[list[_Candidate], list[_Rejected], int]:
    """Primera pasada: plataforma y parche de cada partida completa."""
    candidates: list[_Candidate] = []
    rejected: list[_Rejected] = []
    read = 0
    for platform in Platform:
        matches = _ids(data_dir, RawKind.MATCH, platform)
        timelines = _ids(data_dir, RawKind.TIMELINE, platform)
        for key in sorted(matches | timelines):
            read += 1
            if key not in matches or key not in timelines:
                rejection = Rejection(DISCARDED, "falta_match_o_timeline")
                rejected.append(_Rejected(key, platform, None, rejection))
                continue
            try:
                match = _load(data_dir, platform, key, RawRecord[Match]).payload
                patch = Patch.from_game_version(match.info.game_version)
            except ValueError as error:
                # Un texto de `gameVersion` mal formado no es un fallo del documento.
                detail = (
                    "gameVersion" if "gameVersion no válida" in str(error) else error_detail(error)
                )
                rejection = Rejection(INVALID, "documento_ilegible", detail)
                rejected.append(_Rejected(key, platform, None, rejection))
                continue
            found = match_rejection(match, platform, key)
            if found is None:
                candidates.append(_Candidate(key, platform, patch))
            else:
                rejected.append(_Rejected(key, platform, patch.patch_id, found))
    return candidates, rejected, read


def _load[RecordT: (RawRecord[Match], RawRecord[Timeline])](
    data_dir: Path, platform: Platform, key: str, record_type: type[RecordT]
) -> RecordT:
    kind = RawKind.MATCH if record_type is RawRecord[Match] else RawKind.TIMELINE
    path = raw_path(data_dir / "raw", kind, platform, key)
    return load_raw(path.read_bytes(), record_type)


def _require_static(data_dir: Path, patch_ids: Sequence[int]) -> None:
    missing = [
        str(static_folder(data_dir, patch_id) / name)
        for patch_id in patch_ids
        for name in ("champion.json", "item.json")
        if not (static_folder(data_dir, patch_id) / name).is_file()
    ]
    if missing:
        raise BuildError(f"Faltan datos estáticos: {', '.join(missing)}")


def _batch(
    data_dir: Path, batch: Sequence[_Candidate], tiers: TierIndex, salt: bytes
) -> tuple[dict[CleanTable, pd.DataFrame], list[_Rejected]]:
    """Convierte y valida un lote. Si una fila falla, sale la partida entera de las cuatro."""
    rows: dict[CleanTable, list[Row]] = {table: [] for table in _MATCH_TABLES}
    rejected: list[_Rejected] = []

    def reject(candidate: _Candidate, rejection: Rejection) -> None:
        patch_id = candidate.patch.patch_id
        rejected.append(_Rejected(candidate.match_id, candidate.platform, patch_id, rejection))

    for candidate in batch:
        record = _load(data_dir, candidate.platform, candidate.match_id, RawRecord[Match])
        try:
            timeline = _load(
                data_dir, candidate.platform, candidate.match_id, RawRecord[Timeline]
            ).payload
        except ValueError as error:
            reject(candidate, Rejection(INVALID, "documento_ilegible", error_detail(error)))
            continue
        found = timeline_rejection(timeline, candidate.match_id)
        if found is not None:
            reject(candidate, found)
            continue

        match = record.payload
        tier = partial(_tier_of, tiers, candidate.platform, match.info.queue_id, started_at(match))
        rows[CleanTable.MATCHES].append(match_row(match, candidate.patch, record.fetched_at))
        rows[CleanTable.PARTICIPANTS].extend(
            participant_rows(match, partial(player_key, salt=salt), tier)
        )
        rows[CleanTable.FRAMES].extend(frame_rows(timeline))
        rows[CleanTable.EVENTS].extend(event_rows(timeline))

    frames = {table: to_frame(table, rows[table]) for table in _MATCH_TABLES}
    bad: dict[str, str] = {}
    for table, frame in frames.items():
        for match_id, detail in _schema_failures(table, frame).items():
            bad.setdefault(match_id, detail)
    for candidate in batch:
        if candidate.match_id in bad:
            reject(candidate, Rejection(INVALID, "esquema", bad[candidate.match_id]))
    if bad:
        frames = {
            table: frame[~frame["match_id"].isin(list(bad))].reset_index(drop=True)
            for table, frame in frames.items()
        }
    return frames, rejected


def _tier_of(
    tiers: TierIndex, platform: Platform, queue_id: int, played: datetime, puuid: str
) -> tuple[str | None, float | None]:
    return tiers.lookup(platform, queue_id, puuid, played)


def _schema_failures(table: CleanTable, frame: pd.DataFrame) -> dict[str, str]:
    """`match_id` -> `tabla.columna: regla`. Nunca el valor que falló."""
    try:
        pandera_schema(table).validate(frame, lazy=True)
    except pandera.errors.SchemaErrors as error:
        cases = error.failure_cases
        if cases["index"].isna().any():
            # No apunta a ninguna fila: es un error nuestro, no de los datos.
            columns = sorted({str(c) for c in cases["column"]})
            raise BuildError(f"El esquema de {table.value} no cuadra: {columns}") from None
        failures: dict[str, str] = {}
        for index, column, check in zip(
            cases["index"], cases["column"], cases["check"], strict=True
        ):
            failures.setdefault(
                str(frame["match_id"].iloc[int(index)]), f"{table.value}.{column}: {check}"
            )
        return failures
    return {}


class _Writers:
    """Escribe cada tabla en un temporal y la pone en su sitio al salir sin errores."""

    def __init__(self, targets: Mapping[CleanTable, Path]) -> None:
        self._targets = targets
        self._open: dict[CleanTable, pyarrow.parquet.ParquetWriter] = {}
        self.written: set[Path] = set()

    def __enter__(self) -> "_Writers":
        return self

    def write(self, table: CleanTable, frame: pd.DataFrame) -> None:
        if frame.empty:
            return
        if table not in self._open:
            path = self._temporary(table)
            path.parent.mkdir(parents=True, exist_ok=True)
            self._open[table] = pyarrow.parquet.ParquetWriter(
                path, arrow_schema(table), compression="zstd"
            )
        self._open[table].write_table(to_arrow(table, frame))

    def __exit__(self, exc_type: type[BaseException] | None, *_: object) -> None:
        for writer in self._open.values():
            writer.close()
        for table in self._open:
            if exc_type is None:
                replace_path(self._temporary(table), self._targets[table])
                self.written.add(self._targets[table])
            else:
                self._temporary(table).unlink(missing_ok=True)

    def _temporary(self, table: CleanTable) -> Path:
        return self._targets[table].with_name(f"{PARQUET_NAME}.tmp")


def _remove_stale(clean: Path, written: set[Path]) -> None:
    """Borra particiones que ya no salen de `raw/`. Solo toca los Parquet de nuestras tablas."""
    for table in CleanTable:
        folder = clean / table.value
        if not folder.is_dir():
            continue
        for path in list(_stale_files(folder, written)):
            try:
                path.unlink()
            except PermissionError:
                raise BuildError(f"No se puede borrar {path}: ciérralo y repite.") from None
        # De la más profunda a la menos: quita las carpetas que quedaron vacías.
        for child in sorted(folder.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if child.is_dir() and not any(child.iterdir()):
                child.rmdir()


def _stale_files(folder: Path, written: set[Path]) -> Iterator[Path]:
    for path in folder.rglob(f"{PARQUET_NAME}*"):
        if path.is_file() and path not in written:
            yield path


def _write_rejected(data_dir: Path, rejected: Sequence[_Rejected]) -> None:
    ordered = sorted(rejected, key=lambda r: (r.platform.value, r.match_id))
    table = pyarrow.table(
        {
            "match_id": pyarrow.array([r.match_id for r in ordered], pyarrow.string()),
            "platform": pyarrow.array([r.platform.value for r in ordered], pyarrow.string()),
            "patch_id": pyarrow.array([r.patch_id for r in ordered], pyarrow.int32()),
            "kind": pyarrow.array([r.rejection.kind for r in ordered], pyarrow.string()),
            "rule": pyarrow.array([r.rejection.rule for r in ordered], pyarrow.string()),
            "detail": pyarrow.array([r.rejection.detail for r in ordered], pyarrow.string()),
        }
    )
    target = data_dir / "rejected" / "clean.parquet"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name("clean.parquet.tmp")
    pyarrow.parquet.write_table(table, temporary, compression="zstd")
    replace_path(temporary, target)
