"""Lo publicado cumple el ADR 0004 y no permite reconocer partidas ni jugadores."""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pytest
from srl_data.testing import make_sample
from srl_features.curves import curves
from srl_features.synthetic import synthetic_clean
from srl_ml import publish as module
from srl_ml.publish import NothingToPublishError, PublishReport, main, publish, publish_from
from srl_schemas.api import (
    MIN_GAMES,
    MIN_GAMES_PER_POINT,
    MIN_PLAYERS,
    ChampionDetail,
    Curve,
    Metric,
    Release,
    SpikeList,
)
from srl_schemas.patch import Patch

NOW = datetime(2026, 12, 20, 10, 30, 5, tzinfo=UTC)
FILES = {"release.json", "champions.jsonl", "curves.jsonl", "spikes.jsonl"}


class Published:
    """Una publicación ya leída con los modelos de la API."""

    def __init__(self, folder: Path, report: PublishReport) -> None:
        def lines(name: str) -> list[str]:
            return (folder / name).read_text(encoding="utf-8").splitlines()

        self.folder = folder
        self.report = report
        self.release = Release.model_validate_json((folder / "release.json").read_text("utf-8"))
        self.champions = [ChampionDetail.model_validate_json(x) for x in lines("champions.jsonl")]
        self.curves = [Curve.model_validate_json(x) for x in lines("curves.jsonl")]
        self.spikes = [SpikeList.model_validate_json(x) for x in lines("spikes.jsonl")]


@pytest.fixture(scope="module")
def published(
    clean: duckdb.DuckDBPyConnection, tmp_path_factory: pytest.TempPathFactory
) -> Published:
    root = tmp_path_factory.mktemp("published")
    report = publish_from(clean, root, now=NOW, synthetic=True)
    return Published(root / "patch_id=1624", report)


def _keys(value: Any) -> set[str]:
    """Todos los nombres de campo, a cualquier profundidad."""
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _keys(item)}
    if isinstance(value, list):
        return {key for item in value for key in _keys(item)}
    return set()


def test_no_identity_leaks(clean: duckdb.DuckDBPyConnection, published: Published) -> None:
    """Ni el campo ni el valor: se busca cada identificador real en cada archivo."""
    secrets = {
        value
        for row in clean.execute("SELECT match_id, player_key FROM clean.participants").fetchall()
        for value in row
    }
    assert len(secrets) > 1000
    assert {path.name for path in published.folder.iterdir()} == FILES

    for path in published.folder.iterdir():
        text = path.read_text(encoding="utf-8")
        assert not [secret for secret in secrets if secret in text], path.name
        fields = {key for line in text.splitlines() for key in _keys(json.loads(line))}
        assert fields.isdisjoint({"match_id", "player_key", "puuid", "participant_id"}), path.name


def test_release(published: Published) -> None:
    assert published.release.patch == "16.24"
    assert published.release.release_id == "1624-20261220t103005-synthetic"
    assert published.release.generated_at == NOW
    assert published.report.release == published.release


def test_ficha_curves_and_spikes_agree(published: Published) -> None:
    """Todo segmento de la ficha tiene sus cuatro curvas y su lista de spikes, y nada más."""
    offered = {
        (detail.champion.champion_id, info.segment): info.sample
        for detail in published.champions
        for info in detail.segments
    }
    drawn = {(c.champion_id, c.segment, c.metric): c.sample for c in published.curves}

    assert len(published.champions) == 25
    assert len(drawn) == len(published.curves) == 4 * len(offered)
    for (champion, segment), sample in offered.items():
        assert all(drawn[champion, segment, metric] == sample for metric in Metric)
    assert [(s.champion_id, s.segment) for s in published.spikes] == list(
        dict.fromkeys((s.champion_id, s.segment) for s in published.spikes)
    )
    assert {(s.champion_id, s.segment) for s in published.spikes} == set(offered)
    for detail in published.champions:
        assert set(detail.champion.roles) == {info.segment.role for info in detail.segments}


def test_minimum_sample(published: Published) -> None:
    for curve in published.curves:
        assert curve.sample.games >= MIN_GAMES
        assert curve.sample.players >= MIN_PLAYERS
        for points in (curve.points, curve.baseline):
            assert min(point.games for point in points) >= MIN_GAMES_PER_POINT
            assert [p.minute for p in points] == sorted({p.minute for p in points})


def test_curve_values(clean: duckdb.DuckDBPyConnection, published: Published) -> None:
    table = curves(clean, min_games=1, min_players=1, min_games_per_point=MIN_GAMES_PER_POINT)
    curve = next(c for c in published.curves if c.champion_id == 3 and c.metric is Metric.CS)
    rows = table[
        (table["patch_id"] == 1624)
        & (table["platform"] == curve.segment.platform)
        & (table["tier"] == curve.segment.tier)
        & (table["role"] == curve.segment.role)
        & (table["metric"] == "cs")
    ]
    own, role = rows[rows["champion_id"] == 3], rows[rows["champion_id"].isna()]
    assert [p.p50 for p in curve.points] == own["p50"].round(1).tolist()
    assert [p.games for p in curve.points] == own["games"].tolist()
    assert [p.p90 for p in curve.baseline] == role["p90"].round(1).tolist()


def test_spikes(published: Published) -> None:
    spikes = [spike for item in published.spikes for spike in item.spikes]
    assert len(spikes) == published.report.spikes > 0
    labels = {(spike.kind, spike.label.rsplit(" ", 1)[0]) for spike in spikes}
    assert labels == {("level", "Nivel"), ("item", "Ítem sintético")}
    assert all(spike.ci_low <= spike.delta <= spike.ci_high for spike in spikes)
    for item in published.spikes:
        moments = [spike.median_minute for spike in item.spikes]
        assert moments == sorted(moments)


def test_first_patch_has_no_spikes(
    clean: duckdb.DuckDBPyConnection, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Sin parches anteriores no hay modelo honesto: las curvas salen y los spikes no."""
    with caplog.at_level(logging.WARNING):
        report = publish_from(clean, tmp_path, Patch(16, 22), now=NOW, synthetic=False)
    assert report.curves > 0
    assert report.spikes == 0
    assert report.win_model is None
    assert report.release.release_id == "1622-20261220t103005"
    assert "sin spikes" in caplog.text


def test_useless_model_publishes_no_spikes(tmp_path: Path) -> None:
    """Si el resultado no depende de la ventaja, el modelo no supera a la tasa base."""
    con = synthetic_clean(900, seed=1)
    # En los parches anteriores gana siempre quien va por detrás: el modelo aprende al revés.
    con.execute("UPDATE clean.participants SET win = NOT win WHERE patch_id < 1624")
    report = publish_from(con, tmp_path, now=NOW, synthetic=True)
    assert report.win_model is not None
    assert not report.win_model.beats_baseline
    assert report.spikes == 0
    assert report.curves > 0


def test_interrupted_publication_is_incomplete(
    clean: duckdb.DuckDBPyConnection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si falla a mitad, no queda un release.json viejo que haga pasar por buena la mezcla."""
    publish_from(clean, tmp_path, now=NOW, synthetic=True)
    release = tmp_path / "patch_id=1624" / "release.json"
    assert release.exists()

    def broken(path: Path, documents: object) -> None:
        raise OSError("disco lleno")

    monkeypatch.setattr(module, "_write_lines", broken)
    with pytest.raises(OSError, match="disco lleno"):
        publish_from(clean, tmp_path, now=NOW, synthetic=True)
    assert not release.exists()


def test_unknown_patch(clean: duckdb.DuckDBPyConnection, tmp_path: Path) -> None:
    with pytest.raises(NothingToPublishError, match="no hay partidas"):
        publish_from(clean, tmp_path, Patch(15, 1), synthetic=True)
    assert not list(tmp_path.iterdir())


def test_small_sample_publishes_nothing(tmp_path: Path) -> None:
    """Con `make_sample` real: lee el Parquet y se niega, porque no llega al mínimo."""
    make_sample(tmp_path, matches=12)
    with pytest.raises(NothingToPublishError, match="100 partidas"):
        publish(tmp_path)
    assert not (tmp_path / "published").exists()


def test_command(
    clean: duckdb.DuckDBPyConnection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def sample(data_dir: Path, *, matches: int) -> None:
        assert matches == 1100
        (data_dir / "clean").mkdir()
        (data_dir / "clean" / "_build.json").write_text('{"synthetic": true}', encoding="utf-8")

    # make_sample tarda un minuto con este volumen: aquí se sustituye por la muestra en memoria.
    monkeypatch.setattr(module, "make_sample", sample)
    monkeypatch.setattr(module, "connect", lambda _: clean.cursor())
    main([str(tmp_path), "--sample", "1100", "--patch", "16.23"])

    assert {p.name for p in (tmp_path / "published" / "patch_id=1623").iterdir()} == FILES
    printed = capsys.readouterr().out
    assert "-synthetic" in printed
    assert "Brier" in printed
