"""Qué pasó después de completar un ítem o llegar a un nivel clave, comparado con lo esperable.

`delta` = victorias reales - victorias esperadas según el estado de la partida **justo antes**.
Comparar con lo esperado y no con el 50 % descuenta la ventaja que el equipo ya tenía: quien
completa antes un ítem suele ir ganando. Sigue siendo una asociación, no una causa.
"""

import duckdb
import pandas as pd
from srl_features.segments import create_players_view

_EFFECTS = """
WITH outcomes AS (
    SELECT p.platform, p.tier_band, p.role, p.champion_id, p.player_key,
        s.kind, s.ref_id, s.timestamp_ms / 60000 AS minute,
        p.win::INTEGER - if(p.team_id = 100, e.blue_probability, 1 - e.blue_probability)
            AS surprise
    FROM spike_rows s
    JOIN players p USING (match_id, participant_id)
    JOIN expected_rows e ON e.match_id = s.match_id AND e.minute = s.minute_before
    WHERE p.role IS NOT NULL
),
-- Un campeón sale una vez por partida: las filas de cada grupo son partidas distintas.
grouped AS (
    SELECT coalesce(platform, 'all') AS platform, coalesce(tier_band, 'all') AS tier,
        role, champion_id, kind, ref_id,
        count(*) AS games, count(DISTINCT player_key) AS players,
        median(minute) AS median_minute,
        avg(surprise) AS delta,
        1.96 * stddev_samp(surprise) / sqrt(count(*)) AS margin
    FROM outcomes
    GROUP BY role, champion_id, kind, ref_id, CUBE (platform, tier_band)
    HAVING (grouping(tier_band) = 1 OR tier_band IS NOT NULL)
        AND count(*) >= $min_games AND count(DISTINCT player_key) >= $min_players
)
SELECT platform, tier, role, champion_id, kind, ref_id, games, players, median_minute, delta,
    greatest(delta - margin, -1) AS ci_low, least(delta + margin, 1) AS ci_high
FROM grouped
ORDER BY platform, tier, role, champion_id, median_minute, kind, ref_id
"""


def spike_effects(
    con: duckdb.DuckDBPyConnection,
    spikes: pd.DataFrame,
    expected: pd.DataFrame,
    *,
    min_games: int,
    min_players: int,
) -> pd.DataFrame:
    """Una fila por segmento, campeón y momento, en orden cronológico.

    `spikes` sale de `spike_events`. `expected` trae `match_id`, `minute` y `blue_probability`, de
    un modelo entrenado con **otras** partidas: si las hubiera visto, `delta` tendería a 0.
    """
    create_players_view(con)
    con.register("spike_rows", spikes)
    con.register("expected_rows", expected)
    try:
        return con.execute(_EFFECTS, {"min_games": min_games, "min_players": min_players}).df()
    finally:
        con.unregister("spike_rows")
        con.unregister("expected_rows")
