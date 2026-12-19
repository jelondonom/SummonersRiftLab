"""La revisión de calidad calla con datos sanos y avisa con cada tipo de error."""

import duckdb
import pytest
from srl_features.quality import anomalies, coverage


def test_healthy_data(clean: duckdb.DuckDBPyConnection) -> None:
    table = anomalies(clean)
    assert len(table) == 8
    assert table["matches"].sum() == 0


# Cada sentencia estropea una sola partida: la primera.
@pytest.mark.parametrize(
    ("check", "damage"),
    [
        (
            "participantes distintos de 10",
            "DELETE FROM clean.participants WHERE participant_id = 4 AND match_id = $1",
        ),
        (
            "equipo con un rol repetido",
            "UPDATE clean.participants SET role = 'TOP' "
            "WHERE participant_id IN (1, 2) AND match_id = $1",
        ),
        ("faltan frames", "DELETE FROM clean.frames WHERE frame_index = 5 AND match_id = $1"),
        (
            "frame final ausente o fuera de sitio",
            "UPDATE clean.frames SET is_final = false WHERE match_id = $1",
        ),
        (
            "un acumulado baja",
            "UPDATE clean.frames SET total_gold = 0 WHERE frame_index = 8 AND match_id = $1",
        ),
        (
            "el tiempo no avanza",
            "UPDATE clean.frames SET timestamp_ms = 0 WHERE frame_index = 8 AND match_id = $1",
        ),
        (
            "cs no es la suma de sus partes",
            "UPDATE clean.frames SET minions_killed = minions_killed + 1 "
            "WHERE frame_index = 8 AND match_id = $1",
        ),
        (
            "evento posterior al final",
            "UPDATE clean.events SET timestamp_ms = 9000000 "
            "WHERE event_index = 0 AND match_id = $1",
        ),
    ],
)
def test_detects(scratch: duckdb.DuckDBPyConnection, check: str, damage: str) -> None:
    match = scratch.execute("SELECT min(match_id) FROM clean.matches").fetchone()
    assert match is not None
    scratch.execute(damage, list(match))
    found = anomalies(scratch).set_index("check")["matches"]
    assert found[found > 0].to_dict() == {check: 1}


def test_coverage_adds_up(clean: duckdb.DuckDBPyConnection) -> None:
    table = coverage(clean)
    # Las filas con rol o tier desconocido también aparecen: el hueco se ve.
    assert table["role"].isna().any()
    assert table["tier"].isna().any()
    assert (table["players"] >= 1).all()
    assert set(table["queue_id"]) == {420, 440}
