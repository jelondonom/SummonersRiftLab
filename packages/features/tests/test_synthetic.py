"""El generador cumple el contrato del ADR 0003 y tiene la señal que promete."""

import duckdb
import pandas as pd
import pytest
from srl_features.synthetic import synthetic_clean

TABLES = ("matches", "participants", "frames", "events", "champions", "items")


def test_same_seed_same_data() -> None:
    first, second, other = (synthetic_clean(5, seed=s) for s in (1, 1, 2))
    for table in TABLES:
        query = f"SELECT * FROM clean.{table} ORDER BY ALL"  # noqa: S608 - tabla de una constante
        pd.testing.assert_frame_equal(first.execute(query).df(), second.execute(query).df())
    gold = "SELECT sum(total_gold) FROM clean.frames"
    assert first.execute(gold).fetchone() != other.execute(gold).fetchone()


def test_ten_distinct_players(clean: duckdb.DuckDBPyConnection) -> None:
    sizes = clean.execute(
        "SELECT DISTINCT count(*), count(DISTINCT player_key), count(DISTINCT champion_id) "
        "FROM clean.participants GROUP BY match_id"
    ).fetchall()
    assert sizes == [(10, 10, 10)]


def test_finals_match_last_frame(clean: duckdb.DuckDBPyConnection) -> None:
    row = clean.execute(
        "SELECT count(*), count(*) FILTER (p.gold_earned <> f.total_gold "
        "OR p.champ_level <> f.level) FROM clean.participants p "
        "JOIN clean.frames f USING (match_id, participant_id) WHERE f.is_final"
    ).fetchone()
    assert row == (4000, 0)


def test_gold_lead_wins_more(clean: duckdb.DuckDBPyConnection) -> None:
    row = clean.execute(
        "SELECT avg(gold_earned) FILTER (win) > avg(gold_earned) FILTER (NOT win) "
        "FROM clean.participants"
    ).fetchone()
    assert row == (True,)


def test_needs_matches() -> None:
    with pytest.raises(ValueError, match="matches"):
        synthetic_clean(0)
