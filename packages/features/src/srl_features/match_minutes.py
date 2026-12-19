"""Estado de la partida minuto a minuto, para modelos de probabilidad de victoria post-partida."""

import duckdb
import pandas as pd

from srl_features.schemas import MATCH_MINUTES

# Todo es azul menos rojo. Cada minuto usa su frame y los eventos anteriores a él: nada posterior.
_MATCH_MINUTES = """
WITH teams AS (
    SELECT match_id, participant_id, if(team_id = 100, 1, -1) AS side, win
    FROM clean.participants
),
results AS (
    SELECT match_id, bool_or(win AND side = 1) AS blue_win FROM teams GROUP BY match_id
),
state AS (
    SELECT f.platform, f.patch_id, f.match_id, f.frame_index AS minute,
        any_value(f.timestamp_ms) AS timestamp_ms,
        sum(t.side * f.total_gold) AS gold_diff,
        sum(t.side * f.xp) AS xp_diff,
        sum(t.side * f.cs) AS cs_diff
    FROM clean.frames f
    JOIN teams t USING (match_id, participant_id)
    WHERE NOT f.is_final AND f.frame_index >= 1
    GROUP BY ALL
),
-- El bando de una muerte sale de quien mata: Riot no envía el equipo en CHAMPION_KILL, y una
-- ejecución (sin asesino) no suma a nadie. En el resto, `team_id` es quien se beneficia.
scored AS (
    SELECT e.match_id, e.timestamp_ms, e.type, e.building_type, e.monster_type,
        coalesce(e.monster_sub_type, '') AS monster_sub_type,
        CASE
            WHEN e.type = 'CHAMPION_KILL' THEN t.side
            WHEN e.team_id = 100 THEN 1
            WHEN e.team_id = 200 THEN -1
        END AS side
    FROM clean.events e
    LEFT JOIN teams t ON t.match_id = e.match_id AND t.participant_id = e.killer_id
    WHERE e.type IN ('CHAMPION_KILL', 'BUILDING_KILL', 'ELITE_MONSTER_KILL')
),
objectives AS (
    SELECT s.match_id, s.minute,
        sum(side) FILTER (type = 'CHAMPION_KILL') AS kills_diff,
        sum(side) FILTER (building_type = 'TOWER_BUILDING') AS towers_diff,
        sum(side) FILTER (building_type = 'INHIBITOR_BUILDING') AS inhibitors_diff,
        sum(side) FILTER (monster_type = 'DRAGON' AND monster_sub_type <> 'ELDER_DRAGON')
            AS dragons_diff,
        sum(side) FILTER (monster_sub_type = 'ELDER_DRAGON') AS elders_diff,
        sum(side) FILTER (monster_type = 'BARON_NASHOR') AS barons_diff
    FROM state s
    JOIN scored e ON e.match_id = s.match_id AND e.timestamp_ms <= s.timestamp_ms
    GROUP BY ALL
)
SELECT
    s.platform, s.patch_id, s.match_id, s.minute,
    s.gold_diff::BIGINT AS gold_diff, s.xp_diff::BIGINT AS xp_diff, s.cs_diff::BIGINT AS cs_diff,
    coalesce(o.kills_diff, 0)::BIGINT AS kills_diff,
    coalesce(o.towers_diff, 0)::BIGINT AS towers_diff,
    coalesce(o.inhibitors_diff, 0)::BIGINT AS inhibitors_diff,
    coalesce(o.dragons_diff, 0)::BIGINT AS dragons_diff,
    coalesce(o.elders_diff, 0)::BIGINT AS elders_diff,
    coalesce(o.barons_diff, 0)::BIGINT AS barons_diff,
    r.blue_win,
    1 / count(*) OVER (PARTITION BY s.match_id) AS weight
FROM state s
JOIN results r USING (match_id)
LEFT JOIN objectives o USING (match_id, minute)
ORDER BY s.match_id, s.minute
"""


def match_minutes(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Una fila por partida y minuto completo, desde el minuto 1.

    `blue_win` es el objetivo. `weight` hace que cada partida pese 1 en total al entrenar: depende
    de la duración, así que **no es una variable del modelo**.
    """
    return MATCH_MINUTES.validate(con.execute(_MATCH_MINUTES).df())
