"""Eficiencia de farm: CS frente a las demás partidas del mismo rol, tier, parche y minuto."""

from collections.abc import Sequence

import duckdb
import pandas as pd

from srl_features.schemas import FARM
from srl_features.segments import create_players_view

# Percentil de rango medio: los empates comparten valor y la media de cada grupo es 0.5.
_FARM = """
SELECT
    p.platform, p.patch_id, p.match_id, p.participant_id, f.frame_index AS minute,
    p.champion_id, p.role, p.tier_band AS tier, f.cs,
    (rank() OVER (cohort ORDER BY f.cs) - 1
        + count(*) OVER (PARTITION BY p.patch_id, p.role, p.tier_band, f.frame_index, f.cs) / 2)
        / count(*) OVER cohort AS cs_percentile,
    count(*) OVER cohort AS reference_rows
FROM players p
JOIN clean.frames f USING (platform, patch_id, match_id, participant_id)
WHERE NOT f.is_final
    AND p.role <> 'UTILITY'
    AND p.tier_band IS NOT NULL
    AND list_contains($minutes, f.frame_index)
WINDOW cohort AS (PARTITION BY p.patch_id, p.role, p.tier_band, f.frame_index)
ORDER BY p.match_id, p.participant_id, minute
"""


def farm_percentiles(
    con: duckdb.DuckDBPyConnection, minutes: Sequence[int] = (10, 15, 20)
) -> pd.DataFrame:
    """Una fila por participante y minuto, para agregar después por campeón.

    Sin soportes, porque su CS no mide farm, y sin participantes de rol o tier desconocido,
    porque no hay con quién compararlos. `reference_rows` es el tamaño del grupo de comparación.
    """
    create_players_view(con)
    return FARM.validate(con.execute(_FARM, {"minutes": list(minutes)}).df())
