"""Publica los resultados de un parche para la API (ADR 0004 §5).

    python -m srl_ml.publish <carpeta de datos> [--patch 16.24] [--sample 2400]

Solo salen agregados. Los modelos de `srl_schemas.api` rechazan cualquier campo de más, así que un
`match_id` o un `player_key` no se puede colar.
"""

import argparse
import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd
from pydantic import BaseModel
from srl_data.layout import MANIFEST_NAME, Stage
from srl_data.store import connect
from srl_data.testing import make_sample
from srl_features.curves import curves
from srl_features.match_minutes import match_minutes
from srl_features.spikes import spike_events
from srl_schemas.api import (
    MIN_GAMES,
    MIN_GAMES_PER_POINT,
    MIN_PLAYERS,
    Champion,
    ChampionDetail,
    Curve,
    CurvePoint,
    Metric,
    PlatformFilter,
    Release,
    Role,
    Sample,
    Segment,
    SegmentInfo,
    Spike,
    SpikeList,
    TierBand,
)
from srl_schemas.patch import Patch

from srl_ml.spike_effects import spike_effects
from srl_ml.win_probability import Evaluation, evaluate, fit

logger = logging.getLogger(__name__)

RELEASE_FILE = "release.json"
_QUANTILES = ("p10", "p25", "p50", "p75", "p90")


class NothingToPublishError(RuntimeError):
    """El parche no existe o ningún segmento llega a la muestra mínima."""


@dataclass(frozen=True, slots=True)
class PublishReport:
    """Solo conteos y métricas: se puede pegar en un PR."""

    release: Release
    champions: int
    segments: int
    curves: int
    spikes: int
    win_model: Evaluation | None  # None: no hay parches anteriores para entrenar


@dataclass(frozen=True, slots=True)
class _Content:
    champions: list[ChampionDetail]
    curves: list[Curve]
    spikes: list[SpikeList]
    win_model: Evaluation | None


def publish(
    data_dir: Path, patch: Patch | None = None, *, now: datetime | None = None
) -> PublishReport:
    """Escribe `published/patch_id=<id>/` desde `clean/`. Sin `patch`, el más reciente."""
    manifest = json.loads(
        (data_dir / Stage.CLEAN.value / MANIFEST_NAME).read_text(encoding="utf-8")
    )
    with connect(data_dir) as con:
        return publish_from(
            con, data_dir / "published", patch, now=now, synthetic=bool(manifest.get("synthetic"))
        )


def publish_from(
    con: duckdb.DuckDBPyConnection,
    published_dir: Path,
    patch: Patch | None = None,
    *,
    now: datetime | None = None,
    synthetic: bool,
) -> PublishReport:
    """Igual que `publish`, con una conexión ya abierta. `synthetic` queda en el `release_id`."""
    games_by_patch = dict(
        con.execute("SELECT patch_id, count(*) FROM clean.matches GROUP BY patch_id").fetchall()
    )
    patch_id = patch.patch_id if patch else max(games_by_patch, default=0)
    if patch_id not in games_by_patch:
        raise NothingToPublishError("no hay partidas de ese parche en clean/")
    patch = Patch.from_id(patch_id)

    content = _build(con, patch)
    generated_at = now or datetime.now(UTC)
    release = Release(
        patch=str(patch),
        # Con segundos: publicar dos veces en el mismo minuto debe dar otro ETag.
        release_id=f"{patch_id}-{generated_at.astimezone(UTC):%Y%m%dt%H%M%S}"
        + ("-synthetic" if synthetic else ""),
        generated_at=generated_at,
        games=games_by_patch[patch_id],
    )

    folder = published_dir / f"patch_id={patch_id}"
    folder.mkdir(parents=True, exist_ok=True)
    # Sin release.json la publicación está incompleta: se quita al empezar y se escribe al final.
    (folder / RELEASE_FILE).unlink(missing_ok=True)
    _write_lines(folder / "champions.jsonl", content.champions)
    _write_lines(folder / "curves.jsonl", content.curves)
    _write_lines(folder / "spikes.jsonl", content.spikes)
    _write_lines(folder / RELEASE_FILE, [release])

    return PublishReport(
        release=release,
        champions=len(content.champions),
        segments=sum(len(detail.segments) for detail in content.champions),
        curves=len(content.curves),
        spikes=sum(len(item.spikes) for item in content.spikes),
        win_model=content.win_model,
    )


def _build(con: duckdb.DuckDBPyConnection, patch: Patch) -> _Content:
    table = curves(
        con,
        min_games=MIN_GAMES,
        min_players=MIN_PLAYERS,
        min_games_per_point=MIN_GAMES_PER_POINT,
    )
    table = table[table["patch_id"] == patch.patch_id]
    own = table[table["champion_id"].notna()]
    if own.empty:
        raise NothingToPublishError(
            f"ningún segmento de {patch} llega a {MIN_GAMES} partidas y {MIN_PLAYERS} jugadores"
        )

    baselines = {
        key: _points(rows)
        for key, rows in table[table["champion_id"].isna()].groupby(
            ["platform", "tier", "role", "metric"]
        )
    }
    published: list[Curve] = []
    samples: dict[tuple[int, Segment], Sample] = {}
    for _, rows in own.groupby(["champion_id", "platform", "tier", "role", "metric"]):
        first = rows.iloc[0]  # lo que identifica al segmento es igual en todas sus filas
        champion_id = int(first["champion_id"])
        segment = _segment(patch, first["platform"], first["tier"], first["role"])
        sample = Sample(games=int(first["segment_games"]), players=int(first["segment_players"]))
        samples[champion_id, segment] = sample
        published.append(
            Curve(
                champion_id=champion_id,
                segment=segment,
                metric=Metric(first["metric"]),
                sample=sample,
                points=_points(rows),
                baseline=baselines[
                    first["platform"], first["tier"], first["role"], first["metric"]
                ],
            )
        )

    effects, win_model = _spikes(con, patch)
    return _Content(
        champions=_champions(con, patch, samples),
        curves=published,
        spikes=_spike_lists(con, patch, samples, effects),
        win_model=win_model,
    )


def _segment(patch: Patch, platform: str, tier: str, role: str) -> Segment:
    return Segment(
        patch=str(patch), role=Role(role), tier=TierBand(tier), platform=PlatformFilter(platform)
    )


def _points(rows: pd.DataFrame) -> list[CurvePoint]:
    """Un decimal basta para oro, CS, XP y daño, y aligera el archivo."""
    return [
        CurvePoint(
            minute=row["minute"],
            games=row["games"],
            **{name: round(row[name], 1) for name in _QUANTILES},
        )
        for row in rows.sort_values("minute").to_dict("records")
    ]


def _champions(
    con: duckdb.DuckDBPyConnection, patch: Patch, samples: dict[tuple[int, Segment], Sample]
) -> list[ChampionDetail]:
    names = {
        row[0]: (row[1], row[2])
        for row in con.execute(
            "SELECT champion_id, champion_key, name FROM clean.champions WHERE patch_id = ?",
            [patch.patch_id],
        ).fetchall()
    }
    details = []
    for champion_id in sorted({champion for champion, _ in samples}):
        segments = [
            SegmentInfo(segment=segment, sample=sample)
            for (champion, segment), sample in samples.items()
            if champion == champion_id
        ]
        roles = {info.segment.role for info in segments}
        key, name = names[champion_id]
        details.append(
            ChampionDetail(
                patch=str(patch),
                champion=Champion(
                    champion_id=champion_id,
                    key=key,
                    name=name,
                    roles=[role for role in Role if role in roles],
                ),
                segments=segments,
            )
        )
    return details


def _spikes(
    con: duckdb.DuckDBPyConnection, patch: Patch
) -> tuple[pd.DataFrame | None, Evaluation | None]:
    """Efectos del parche, con un modelo entrenado solo con parches anteriores."""
    minutes = match_minutes(con)
    train = minutes[minutes["patch_id"] < patch.patch_id]
    current = minutes[minutes["patch_id"] == patch.patch_id]
    if train.empty:
        logger.warning("%s no tiene parches anteriores: se publica sin spikes.", patch)
        return None, None

    model = fit(train)
    quality = evaluate(model, current)
    if not quality.beats_baseline:
        logger.warning("El modelo no mejora a la tasa base en %s: se publica sin spikes.", patch)
        return None, quality

    expected = current[["match_id", "minute"]].assign(blue_probability=model.predict(current))
    spikes = spike_events(con)
    effects = spike_effects(
        con,
        spikes[spikes["patch_id"] == patch.patch_id],
        expected,
        min_games=MIN_GAMES,
        min_players=MIN_PLAYERS,
    )
    return effects, quality


def _spike_lists(
    con: duckdb.DuckDBPyConnection,
    patch: Patch,
    samples: dict[tuple[int, Segment], Sample],
    effects: pd.DataFrame | None,
) -> list[SpikeList]:
    """Una lista por cada segmento de la ficha, vacía si ningún momento tiene muestra.

    Así la API responde 200 en todo segmento que la propia ficha ofrece.
    """
    items = dict(
        con.execute(
            "SELECT item_id, name FROM clean.items WHERE patch_id = ?", [patch.patch_id]
        ).fetchall()
    )
    found: dict[tuple[int, Segment], list[Spike]] = {}
    # `effects` ya viene en orden cronológico, nunca por `delta`: no es un ranking.
    for row in effects.to_dict("records") if effects is not None else []:
        key = (row["champion_id"], _segment(patch, row["platform"], row["tier"], row["role"]))
        found.setdefault(key, []).append(
            Spike(
                kind=row["kind"],
                ref_id=row["ref_id"],
                label=items[row["ref_id"]] if row["kind"] == "item" else f"Nivel {row['ref_id']}",
                median_minute=round(row["median_minute"], 1),
                delta=round(row["delta"], 4),
                ci_low=round(row["ci_low"], 4),
                ci_high=round(row["ci_high"], 4),
                sample=Sample(games=row["games"], players=row["players"]),
            )
        )
    return [
        SpikeList(champion_id=champion, segment=segment, spikes=found.get((champion, segment), []))
        for champion, segment in samples
    ]


def _write_lines(path: Path, documents: Iterable[BaseModel]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        file.writelines(document.model_dump_json() + "\n" for document in documents)


def main(arguments: list[str] | None = None) -> None:
    """Punto de entrada. Imprime el informe, que solo lleva conteos y métricas."""
    parser = argparse.ArgumentParser(prog="python -m srl_ml.publish", description=__doc__)
    parser.add_argument("data_dir", type=Path)
    parser.add_argument("--patch", help="por ejemplo 16.24; por defecto, el más reciente")
    parser.add_argument(
        "--sample",
        type=int,
        metavar="PARTIDAS",
        help="crea antes un clean/ sintético en esa carpeta; falla si ya tiene datos reales",
    )
    options = parser.parse_args(arguments)
    if options.sample:
        make_sample(options.data_dir, matches=options.sample)
    patch = Patch.from_game_version(options.patch) if options.patch else None
    report = publish(options.data_dir, patch)

    print(f"{report.release.release_id}: {report.release.games} partidas")
    print(
        f"{report.champions} campeones, {report.segments} segmentos, "
        f"{report.curves} curvas, {report.spikes} spikes"
    )
    if report.win_model:
        model = report.win_model
        print(
            f"Modelo: Brier {model.brier:.3f} (tasa base {model.baseline_brier:.3f}), "
            f"AUC {model.auc:.3f}, ECE {model.calibration_error:.3f}"
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
