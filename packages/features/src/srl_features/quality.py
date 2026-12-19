"""Revisión de calidad del EDA: qué muestra hay y qué partidas no cuadran. Solo conteos."""

import duckdb
import pandas as pd

from srl_features.segments import create_players_view

_COVERAGE = """
SELECT p.patch_id, p.platform, m.queue_id, p.role, p.tier_band AS tier,
    count(DISTINCT p.match_id) AS games, count(DISTINCT p.player_key) AS players
FROM players p
JOIN clean.matches m USING (platform, patch_id, match_id)
GROUP BY ALL
ORDER BY ALL
"""

# Cada rama devuelve las partidas que fallan una comprobación.
_ANOMALIES = """
WITH steps AS (
    SELECT match_id, participant_id, frame_index, is_final, timestamp_ms,
        total_gold, xp, level, minions_killed, jungle_minions_killed, cs, damage_to_champions,
        lag(COLUMNS(['total_gold', 'xp', 'level', 'cs', 'damage_to_champions', 'timestamp_ms']))
            OVER (PARTITION BY match_id, participant_id ORDER BY frame_index) AS 'before_\\0'
    FROM clean.frames
),
ends AS (
    SELECT match_id, participant_id, count(*) AS n, max(frame_index) AS last_index,
        count(*) FILTER (is_final) AS finals, arg_max(is_final, frame_index) AS ends_final
    FROM clean.frames GROUP BY ALL
),
failures AS (
    SELECT 'participantes distintos de 10' AS check_name, match_id
    FROM clean.participants GROUP BY match_id HAVING count(*) <> 10
    UNION ALL
    SELECT 'equipo con un rol repetido', match_id
    FROM clean.participants WHERE role IS NOT NULL
    GROUP BY match_id, team_id, role HAVING count(*) > 1
    UNION ALL
    SELECT 'faltan frames', match_id FROM ends WHERE n <> last_index + 1
    UNION ALL
    SELECT 'frame final ausente o fuera de sitio', match_id
    FROM ends WHERE finals <> 1 OR NOT ends_final
    UNION ALL
    SELECT 'un acumulado baja', match_id FROM steps
    WHERE total_gold < before_total_gold OR xp < before_xp OR level < before_level
        OR cs < before_cs OR damage_to_champions < before_damage_to_champions
    UNION ALL
    SELECT 'el tiempo no avanza', match_id FROM steps WHERE timestamp_ms <= before_timestamp_ms
    UNION ALL
    SELECT 'cs no es la suma de sus partes', match_id
    FROM steps WHERE cs <> minions_killed + jungle_minions_killed
    UNION ALL
    SELECT 'evento posterior al final', e.match_id
    FROM clean.events e
    JOIN (SELECT match_id, max(timestamp_ms) AS end_ms FROM steps GROUP BY match_id) m
        ON m.match_id = e.match_id
    WHERE e.timestamp_ms > m.end_ms
),
checks AS (
    SELECT unnest([
        'participantes distintos de 10', 'equipo con un rol repetido', 'faltan frames',
        'frame final ausente o fuera de sitio', 'un acumulado baja', 'el tiempo no avanza',
        'cs no es la suma de sus partes', 'evento posterior al final'
    ]) AS check_name
)
SELECT c.check_name AS "check", count(DISTINCT f.match_id) AS matches
FROM checks c LEFT JOIN failures f USING (check_name)
GROUP BY c.check_name ORDER BY c.check_name
"""


def coverage(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Partidas y jugadores distintos por parche, servidor, cola, rol y tier."""
    create_players_view(con)
    return con.execute(_COVERAGE).df()


def anomalies(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Partidas afectadas por cada comprobación. Todas aparecen, también las que dan 0."""
    return con.execute(_ANOMALIES).df()
