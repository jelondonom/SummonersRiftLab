"""Momentos candidatos a power spike: primer ítem completo de cada tipo y niveles 6, 11 y 16."""

import duckdb
import pandas as pd

from srl_features.schemas import SPIKE_EVENTS

# Un ítem "completo" se hace con receta y es caro. El mínimo deja fuera botas, ítems de soporte y
# las transformaciones sin receta (Muramana), que no se compran. Comprobado con Data Dragon 16.24.1.
COMPLETED_ITEM_GOLD = 2000
KEY_LEVELS = (6, 11, 16)

_ITEM_EVENTS = """
SELECT e.platform, e.patch_id, e.match_id, e.participant_id, e.timestamp_ms, e.type,
    i.item_id AS ref_id
FROM clean.events e
JOIN clean.items i
    ON i.patch_id = e.patch_id
    AND i.item_id = if(e.type = 'ITEM_UNDO', e.before_id, e.item_id)
WHERE e.type IN ('ITEM_PURCHASED', 'ITEM_UNDO')
    AND e.participant_id IS NOT NULL
    AND i.on_summoners_rift AND i.gold_total >= $min_gold AND len(i.builds_from) > 0
ORDER BY e.match_id, e.event_index
"""

# ASOF elige el último minuto completo anterior al evento: de ahí salen las variables de
# emparejamiento, para no usar un estado que el propio spike ya cambió.
_SPIKES = """
WITH first_time AS (
    SELECT platform, patch_id, match_id, participant_id, 'item' AS kind, ref_id,
        min(timestamp_ms) AS timestamp_ms
    FROM kept_items GROUP BY ALL
    UNION ALL
    SELECT platform, patch_id, match_id, participant_id, 'level', level, min(timestamp_ms)
    FROM clean.events
    WHERE type = 'LEVEL_UP' AND participant_id IS NOT NULL AND list_contains($levels, level)
    GROUP BY ALL
),
minutes AS (
    SELECT match_id, participant_id, frame_index, timestamp_ms FROM clean.frames WHERE NOT is_final
)
SELECT s.platform, s.patch_id, s.match_id, s.participant_id, s.kind,
    s.ref_id::INTEGER AS ref_id, s.timestamp_ms, m.frame_index AS minute_before
FROM first_time s
ASOF JOIN minutes m
    ON m.match_id = s.match_id AND m.participant_id = s.participant_id
    AND s.timestamp_ms > m.timestamp_ms
ORDER BY s.match_id, s.participant_id, s.timestamp_ms, s.kind, s.ref_id
"""


def spike_events(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Primera vez que cada participante completa un ítem o llega a un nivel clave.

    Solo dice **cuándo** ocurrió. Medir si cambió algo exige comparar con partidas parecidas
    (`packages/ml/PLAN.md` §5.2): quien completa antes un ítem suele ir ya por delante.
    """
    bought = con.execute(_ITEM_EVENTS, {"min_gold": COMPLETED_ITEM_GOLD}).df()
    con.register("kept_items", _drop_undone(bought))
    try:
        spikes = con.execute(_SPIKES, {"levels": list(KEY_LEVELS)}).df()
    finally:
        con.unregister("kept_items")
    return SPIKE_EVENTS.validate(spikes)


def _drop_undone(items: pd.DataFrame) -> pd.DataFrame:
    """Quita las compras deshechas. Cada ITEM_UNDO anula la última compra viva de ese ítem."""
    alive: dict[tuple[str, int, int], list[int]] = {}
    rows = zip(
        items["match_id"], items["participant_id"], items["ref_id"], items["type"], strict=True
    )
    for position, (match, participant, item, kind) in enumerate(rows):
        purchases = alive.setdefault((match, participant, item), [])
        if kind == "ITEM_PURCHASED":
            purchases.append(position)
        elif purchases:
            purchases.pop()
    kept = sorted(position for purchases in alive.values() for position in purchases)
    return items.iloc[kept].drop(columns="type")
