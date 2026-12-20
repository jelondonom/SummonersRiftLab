"""Seudónimo, rutas, muestra sintética, lectura y features."""

import logging
from pathlib import Path

import pandas as pd
import pandera.errors
import pandera.pandas as pa
import pytest
from srl_data.build import build_clean
from srl_data.layout import CleanTable, Stage, partition_path
from srl_data.players import load_or_create_salt, player_key
from srl_data.schemas import to_frame
from srl_data.store import CleanNotReadyError, connect, write_features
from srl_data.testing import make_raw, make_sample
from srl_schemas.platform import Platform

FEATURE = pa.DataFrameSchema(
    {
        "platform": pa.Column(str),
        "patch_id": pa.Column(int),
        "games": pa.Column(int, pa.Check.ge(1)),
    }
)


def _feature(games: int = 3) -> pd.DataFrame:
    return pd.DataFrame(
        {"platform": ["la1", "all"], "patch_id": [1624, 1624], "games": [games, games + 1]}
    )


def _rows(data_dir: Path, sql: str) -> list[tuple[object, ...]]:
    con = connect(data_dir)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_partition_path(tmp_path: Path) -> None:
    assert partition_path(tmp_path, Stage.CLEAN, "frames", 1624, Platform.LAN) == (
        tmp_path / "clean" / "frames" / "platform=la1" / "patch_id=1624" / "data.parquet"
    )
    assert partition_path(tmp_path, Stage.CLEAN, "items", 1624) == (
        tmp_path / "clean" / "items" / "patch_id=1624" / "data.parquet"
    )


def test_player_key_is_stable_per_salt(tmp_path: Path) -> None:
    salt = load_or_create_salt(tmp_path)

    assert load_or_create_salt(tmp_path) == salt
    assert player_key("puuid-1", salt) == player_key("puuid-1", salt)
    assert player_key("puuid-1", salt) != player_key("puuid-2", salt)
    assert player_key("puuid-1", salt) != player_key("puuid-1", bytes(32))
    assert len(player_key("puuid-1", salt)) == 16


def test_damaged_salt_fails(tmp_path: Path) -> None:
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "player_salt").write_bytes(b"corta")

    with pytest.raises(ValueError, match="dañado"):
        load_or_create_salt(tmp_path)


def test_sample_has_two_platforms_and_three_patches(tmp_path: Path) -> None:
    make_sample(tmp_path, matches=6, seed=1)
    players = "SELECT player_key, tier FROM clean.participants ORDER BY ALL"
    first = _rows(tmp_path, players)

    assert _rows(
        tmp_path, "SELECT DISTINCT platform, patch_id FROM clean.matches ORDER BY ALL"
    ) == [
        ("la1", 1622),
        ("la1", 1623),
        ("la1", 1624),
        ("la2", 1622),
        ("la2", 1623),
        ("la2", 1624),
    ]
    assert not (tmp_path / "raw").exists()
    assert not (tmp_path / "private").exists()

    make_sample(tmp_path, matches=6, seed=1)  # se puede repetir sobre otra muestra
    assert _rows(tmp_path, players) == first


def test_sample_never_overwrites_real_data(tmp_path: Path) -> None:
    with_raw, with_clean = tmp_path / "raw_real", tmp_path / "clean_real"
    make_raw(with_raw, matches=2)
    make_raw(with_clean, matches=2)
    build_clean(with_clean)
    (with_clean / "raw").rename(with_clean / "raw_movido")

    for folder in (with_raw, with_clean):
        with pytest.raises(FileExistsError):
            make_sample(folder, matches=2)


def test_make_raw_needs_matches(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="al menos 1"):
        make_raw(tmp_path, matches=0)


def test_connect_needs_a_finished_build(tmp_path: Path) -> None:
    with pytest.raises(CleanNotReadyError):
        connect(tmp_path)


def test_to_frame_keeps_types_without_rows() -> None:
    frame = to_frame(CleanTable.EVENTS, [])

    assert str(frame["killer_id"].dtype) == "Int64"


def test_write_and_read_features(tmp_path: Path) -> None:
    make_sample(tmp_path, matches=2)
    write_features(tmp_path, "curves", _feature(), FEATURE)
    write_features(tmp_path, "curves", _feature(games=10), FEATURE)  # reemplaza la tabla entera

    assert _rows(
        tmp_path, "SELECT platform, patch_id, games FROM features.curves ORDER BY games"
    ) == [("la1", 1624, 10), ("all", 1624, 11)]
    assert sorted(p.name for p in (tmp_path / "features").iterdir()) == ["curves"]


def test_stale_features_are_hidden(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    make_sample(tmp_path, matches=2)
    write_features(tmp_path, "curves", _feature(), FEATURE)
    make_sample(tmp_path, matches=2)  # nuevo build_id
    (tmp_path / "features" / "curves.new").mkdir()

    with caplog.at_level(logging.WARNING):
        con = connect(tmp_path)

    assert "obsoleta" in caplog.text
    assert not con.execute(
        "SELECT * FROM information_schema.tables WHERE table_schema = 'features'"
    ).fetchall()
    con.close()


@pytest.mark.parametrize(
    ("name", "frame"),
    [
        ("../clean", _feature()),
        ("Curvas", _feature()),
        ("curves", _feature().drop(columns="platform")),
        ("curves", _feature().assign(platform="../x")),
        ("curves", _feature().assign(platform=None)),
    ],
)
def test_write_features_rejects(tmp_path: Path, name: str, frame: pd.DataFrame) -> None:
    make_sample(tmp_path, matches=2)

    with pytest.raises(ValueError):
        write_features(tmp_path, name, frame, FEATURE)


def test_write_features_validates(tmp_path: Path) -> None:
    make_sample(tmp_path, matches=2)

    with pytest.raises(pandera.errors.SchemaError):
        write_features(tmp_path, "curves", _feature(games=-5), FEATURE)
