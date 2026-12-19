"""Curvas por minuto: cómo crecen oro, CS, XP y daño de cada campeón y de su rol."""

import duckdb
import pandas as pd

from srl_features.schemas import CURVES, METRICS
from srl_features.segments import create_players_view

# CUBE calcula cada segmento y también sus totales: todas las plataformas, todos los tiers y todos
# los campeones del rol (la referencia). GROUPING distingue un total de un tier desconocido.
_CURVES = """
WITH rows AS (
    SELECT p.*, f.frame_index AS minute,
        f.total_gold, f.cs, f.xp, f.damage_to_champions
    FROM players p
    JOIN clean.frames f USING (platform, patch_id, match_id, participant_id)
    WHERE NOT f.is_final AND p.role IS NOT NULL
),
segments AS (
    SELECT patch_id, role, platform, tier_band, champion_id,
        grouping(platform) AS all_platforms, grouping(tier_band) AS all_tiers,
        grouping(champion_id) AS all_champions,
        count(DISTINCT match_id) AS segment_games,
        count(DISTINCT player_key) AS segment_players
    FROM players
    WHERE role IS NOT NULL
    GROUP BY patch_id, role, CUBE (platform, tier_band, champion_id)
),
points AS (
    SELECT patch_id, role, platform, tier_band, champion_id, minute,
        grouping(platform) AS all_platforms, grouping(tier_band) AS all_tiers,
        grouping(champion_id) AS all_champions,
        count(DISTINCT match_id) AS games,
        quantile_cont(total_gold, [0.1, 0.25, 0.5, 0.75, 0.9]) AS gold,
        quantile_cont(cs, [0.1, 0.25, 0.5, 0.75, 0.9]) AS cs,
        quantile_cont(xp, [0.1, 0.25, 0.5, 0.75, 0.9]) AS xp,
        quantile_cont(damage_to_champions, [0.1, 0.25, 0.5, 0.75, 0.9]) AS damage
    FROM rows
    GROUP BY patch_id, role, minute, CUBE (platform, tier_band, champion_id)
)
SELECT
    p.patch_id,
    coalesce(p.platform, 'all') AS platform,
    coalesce(p.tier_band, 'all') AS tier,
    p.role, p.champion_id, p.minute, p.games, s.segment_games, s.segment_players,
    p.gold, p.cs, p.xp, p.damage
FROM points p
JOIN segments s
    ON s.patch_id = p.patch_id AND s.role = p.role
    AND s.platform IS NOT DISTINCT FROM p.platform
    AND s.tier_band IS NOT DISTINCT FROM p.tier_band
    AND s.champion_id IS NOT DISTINCT FROM p.champion_id
    AND s.all_platforms = p.all_platforms
    AND s.all_tiers = p.all_tiers
    AND s.all_champions = p.all_champions
WHERE (p.all_tiers = 1 OR p.tier_band IS NOT NULL)
    AND s.segment_games >= $min_games
    AND s.segment_players >= $min_players
    AND p.games >= $min_games_per_point
ORDER BY ALL
"""


def curves(
    con: duckdb.DuckDBPyConnection, *, min_games: int, min_players: int, min_games_per_point: int
) -> pd.DataFrame:
    """Cuantiles por minuto de cada segmento con muestra suficiente.

    Los mínimos no tienen valor por defecto: los fija el ADR 0004 en `srl_schemas.api`.
    Cada curva describe las partidas que **llegaron** a ese minuto; `games` dice cuántas son.
    """
    create_players_view(con)
    wide = con.execute(
        _CURVES,
        {
            "min_games": min_games,
            "min_players": min_players,
            "min_games_per_point": min_games_per_point,
        },
    ).df()

    ids = [c for c in wide.columns if c not in METRICS]
    long = wide.melt(id_vars=ids, value_vars=list(METRICS), var_name="metric", value_name="q")
    for position, name in enumerate(("p10", "p25", "p50", "p75", "p90")):
        # Al interpolar valores iguales sale 306.00000000000006: sin redondear, p10 > p25.
        long[name] = [round(float(q[position]), 6) for q in long["q"]]
    return CURVES.validate(long[list(CURVES.columns)])
