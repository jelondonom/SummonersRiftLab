"""Las curvas coinciden con un cálculo directo y respetan la muestra mínima."""

import duckdb
import pandas as pd
import pytest
from srl_features.curves import curves

NO_LIMITS = {"min_games": 1, "min_players": 1, "min_games_per_point": 1}


@pytest.fixture(scope="module")
def table(clean: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return curves(clean, **NO_LIMITS)


@pytest.fixture(scope="module")
def raw(clean: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Las mismas filas, sin pasar por el SQL de las curvas."""
    frames = clean.execute("SELECT * FROM clean.frames WHERE NOT is_final").df()
    players = clean.execute(
        "SELECT match_id, participant_id, champion_id, role, tier FROM clean.participants"
    ).df()
    return frames.merge(players, on=["match_id", "participant_id"])


def _curve(table: pd.DataFrame, **segment: object) -> pd.DataFrame:
    for column, value in segment.items():
        table = table[table[column].isna() if value is None else table[column] == value]
    return table.set_index("minute").sort_index()


def test_champion_curve(table: pd.DataFrame, raw: pd.DataFrame) -> None:
    got = _curve(
        table, patch_id=1623, platform="la1", tier="all", role="TOP", champion_id=1, metric="gold"
    )
    rows = raw[(raw["patch_id"] == 1623) & (raw["platform"] == "la1")]
    rows = rows[(rows["role"] == "TOP") & (rows["champion_id"] == 1)]
    expected = rows.groupby("frame_index")["total_gold"]

    assert got["p50"].tolist() == pytest.approx(expected.median().tolist())
    assert got["p90"].tolist() == pytest.approx(expected.quantile(0.9).tolist())
    assert got["games"].tolist() == expected.size().tolist()


def test_role_baseline_counts_games_not_rows(table: pd.DataFrame, raw: pd.DataFrame) -> None:
    """La referencia del rol tiene dos filas por partida, pero cuenta partidas."""
    got = _curve(
        table, patch_id=1624, platform="all", tier="all", role="MIDDLE", champion_id=None,
        metric="cs",
    )  # fmt: skip
    rows = raw[(raw["patch_id"] == 1624) & (raw["role"] == "MIDDLE")]
    at_ten = rows[rows["frame_index"] == 10]

    assert got.loc[10, "p50"] == pytest.approx(at_ten["cs"].median())
    assert got.loc[10, "games"] == at_ten["match_id"].nunique()
    assert len(at_ten) > at_ten["match_id"].nunique()


def test_unknown_tier_only_in_all(table: pd.DataFrame, raw: pd.DataFrame) -> None:
    """Un tier nulo cuenta en `all`, sin crear un segmento propio ni duplicarlo."""
    segment = {"patch_id": 1622, "platform": "all", "role": "JUNGLE", "champion_id": None}
    all_tiers = _curve(table, **segment, tier="all", metric="xp")
    emerald = _curve(table, **segment, tier="emerald", metric="xp")
    rows = raw[(raw["patch_id"] == 1622) & (raw["role"] == "JUNGLE") & (raw["frame_index"] == 5)]

    assert rows["tier"].isna().any()
    assert all_tiers.loc[5, "p50"] == pytest.approx(rows["xp"].median())
    assert emerald.loc[5, "p50"] == pytest.approx(
        rows.loc[rows["tier"] == "EMERALD", "xp"].median()
    )


def test_minimum_sample(clean: duckdb.DuckDBPyConnection, table: pd.DataFrame) -> None:
    limited = curves(clean, min_games=50, min_players=45, min_games_per_point=30)

    assert 0 < len(limited) < len(table)
    assert limited["segment_games"].min() >= 50
    assert limited["segment_players"].min() >= 45
    assert limited["games"].min() >= 30


def test_recovers_scaling(table: pd.DataFrame) -> None:
    """En TOP, el campeón 1 va fuerte al principio y el 5 remonta después."""
    segment = {"patch_id": 1623, "platform": "all", "tier": "all", "role": "TOP", "metric": "gold"}
    early = _curve(table, **segment, champion_id=1)["p50"]
    late = _curve(table, **segment, champion_id=5)["p50"]

    assert early[10] > late[10]
    assert late[25] - late[15] > early[25] - early[15]
