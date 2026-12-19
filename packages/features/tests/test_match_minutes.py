"""Diferencias azul menos rojo, y sobre todo: ninguna fila mira al futuro."""

import duckdb
import pandas as pd
import pytest
from srl_features.match_minutes import match_minutes


def test_gold_diff_by_hand(clean: duckdb.DuckDBPyConnection) -> None:
    table = match_minutes(clean).set_index(["match_id", "minute"])
    frames = clean.execute(
        "SELECT match_id, frame_index AS minute, participant_id, total_gold "
        "FROM clean.frames WHERE NOT is_final AND frame_index > 0"
    ).df()
    sign = frames["participant_id"].le(5).map({True: 1, False: -1})
    expected = (frames["total_gold"] * sign).groupby([frames["match_id"], frames["minute"]]).sum()

    pd.testing.assert_series_equal(table["gold_diff"], expected, check_names=False)


def test_each_match_weighs_one(clean: duckdb.DuckDBPyConnection) -> None:
    totals = match_minutes(clean).groupby("match_id")["weight"].sum()
    assert len(totals) == 400
    assert totals.tolist() == pytest.approx([1.0] * 400)


def test_no_future_leakage(scratch: duckdb.DuckDBPyConnection) -> None:
    """Borrar todo lo posterior al minuto 12 no cambia las filas hasta el minuto 12."""
    before = match_minutes(scratch)
    cut = scratch.execute(
        "SELECT max(timestamp_ms) FROM clean.frames WHERE frame_index = 12 AND NOT is_final"
    ).fetchone()
    assert cut is not None
    scratch.execute("DELETE FROM clean.events WHERE timestamp_ms > ?", [cut[0]])
    scratch.execute("DELETE FROM clean.frames WHERE timestamp_ms > ?", [cut[0]])
    after = match_minutes(scratch)

    # `weight` depende de la duración: por eso no es una variable del modelo.
    early = before[before["minute"] <= 12].drop(columns="weight").reset_index(drop=True)
    assert len(before) > len(early) > 0
    pd.testing.assert_frame_equal(early, after.drop(columns="weight"))


def test_events_count_from_their_minute(scratch: duckdb.DuckDBPyConnection) -> None:
    """Cada suceso suma a quien corresponde, desde el primer frame posterior a él."""
    match = scratch.execute("SELECT min(match_id) FROM clean.matches").fetchone()
    assert match is not None
    scratch.execute("DELETE FROM clean.events")
    scratch.execute("DELETE FROM clean.frames WHERE match_id <> ?", match)
    scratch.executemany(
        "INSERT INTO clean.events BY NAME SELECT 'la1' AS platform, 1624 AS patch_id, "
        "$1 AS match_id, $2 AS event_index, $3 AS timestamp_ms, $4 AS type, $5 AS killer_id, "
        "$6 AS team_id, $7 AS building_type, $8 AS monster_type, $9 AS monster_sub_type",
        [
            (*match, 0, 150_000, "CHAMPION_KILL", 7, None, None, None, None),  # rojo, minuto 3
            (*match, 1, 151_000, "CHAMPION_KILL", 0, None, None, None, None),  # ejecución
            (*match, 2, 210_000, "BUILDING_KILL", 0, 100, "TOWER_BUILDING", None, None),
            (*match, 3, 270_000, "BUILDING_KILL", 2, 100, "INHIBITOR_BUILDING", None, None),
            (*match, 4, 330_000, "ELITE_MONSTER_KILL", 2, 100, None, "DRAGON", "FIRE_DRAGON"),
            (*match, 5, 390_000, "ELITE_MONSTER_KILL", 8, 200, None, "DRAGON", "ELDER_DRAGON"),
            (*match, 6, 450_000, "ELITE_MONSTER_KILL", 8, 200, None, "BARON_NASHOR", None),
        ],
    )
    table = match_minutes(scratch).set_index("minute")

    columns = ["kills_diff", "towers_diff", "inhibitors_diff"]
    columns += ["dragons_diff", "elders_diff", "barons_diff"]
    assert table.loc[2, columns].tolist() == [0, 0, 0, 0, 0, 0]
    assert table.loc[3, columns].tolist() == [-1, 0, 0, 0, 0, 0]
    assert table.loc[8, columns].tolist() == [-1, 1, 1, 1, -1, -1]
