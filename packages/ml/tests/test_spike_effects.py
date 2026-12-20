"""`delta` es lo ganado menos lo esperado, visto desde el equipo de cada jugador."""

import duckdb
import pandas as pd
import pytest
from srl_features.match_minutes import match_minutes
from srl_features.spikes import spike_events
from srl_ml.spike_effects import spike_effects


@pytest.fixture(scope="module")
def spikes(clean: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return spike_events(clean)


def _expected(clean: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Un modelo que acierta siempre: 1 si gana el azul, 0 si gana el rojo."""
    minutes = match_minutes(clean)
    return minutes[["match_id", "minute"]].assign(
        blue_probability=minutes["blue_win"].astype("float64")
    )


def test_nothing_left_to_explain(clean: duckdb.DuckDBPyConnection, spikes: pd.DataFrame) -> None:
    """Si lo esperado ya es el resultado, no queda efecto en ninguno de los dos equipos."""
    table = spike_effects(clean, spikes, _expected(clean), min_games=100, min_players=30)
    assert len(table) > 0
    assert (table["delta"] == 0).all()
    assert (table["ci_low"] == 0).all()


def test_delta_by_hand(clean: duckdb.DuckDBPyConnection, spikes: pd.DataFrame) -> None:
    expected = _expected(clean).assign(blue_probability=0.4)
    table = spike_effects(clean, spikes, expected, min_games=100, min_players=30)
    row = table[
        (table["platform"] == "all")
        & (table["tier"] == "all")
        & (table["champion_id"] == 1)
        & (table["kind"] == "level")
        & (table["ref_id"] == 11)
    ].iloc[0]

    players = clean.execute("SELECT * FROM clean.participants WHERE champion_id = 1").df()
    rows = spikes[(spikes["kind"] == "level") & (spikes["ref_id"] == 11)].merge(
        players[players["role"].notna()], on=["match_id", "participant_id"]
    )
    chance = rows["team_id"].map({100: 0.4, 200: 0.6})
    surprise = rows["win"].astype("float64") - chance
    margin = 1.96 * surprise.std() / len(rows) ** 0.5

    assert row["games"] == len(rows)
    assert row["players"] == rows["player_key"].nunique()
    assert row["delta"] == pytest.approx(surprise.mean())
    assert row["ci_low"] == pytest.approx(surprise.mean() - margin)
    assert row["ci_high"] == pytest.approx(surprise.mean() + margin)
    assert row["median_minute"] == pytest.approx((rows["timestamp_ms"] / 60_000).median())


def test_minimum_sample(clean: duckdb.DuckDBPyConnection, spikes: pd.DataFrame) -> None:
    table = spike_effects(clean, spikes, _expected(clean), min_games=150, min_players=140)
    assert len(table) > 0
    assert table["games"].min() >= 150
    assert table["players"].min() >= 140
