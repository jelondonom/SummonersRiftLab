"""Cómo se agrupa el tier oficial. Solo segmenta: no es una puntuación ni estima MMR."""

import duckdb

# Vista temporal que usan las demás consultas. Un tier desconocido queda nulo.
_PLAYERS = """
CREATE OR REPLACE TEMP VIEW players AS
SELECT
    platform, patch_id, match_id, participant_id, player_key, team_id, champion_id, role, win,
    CASE
        WHEN tier = 'EMERALD' THEN 'emerald'
        WHEN tier = 'DIAMOND' THEN 'diamond'
        WHEN tier IN ('MASTER', 'GRANDMASTER', 'CHALLENGER') THEN 'master_plus'
    END AS tier_band
FROM clean.participants
"""


def create_players_view(con: duckdb.DuckDBPyConnection) -> None:
    """Crea `players`: participantes con `tier_band` y sin las columnas marcadas como final."""
    con.execute(_PLAYERS)
