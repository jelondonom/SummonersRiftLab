"""Tier de cada jugador según la foto de league-v4 más cercana (ADR 0003 §4).

Es el elo al hacer la foto, no al jugar, y solo se conoce a quien aparece en las fotos.
"""

import logging
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import JsonValue, ValidationError
from srl_schemas.base import RiotModel
from srl_schemas.league import ApexLeagueItem, LeagueEntry
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, load_raw

logger = logging.getLogger(__name__)

MAX_GAP = timedelta(days=14)
# Cola de league-v4 -> queueId de match-v5. `srl_data` no importa el cliente ni la ingesta.
QUEUE_IDS = {"RANKED_SOLO_5x5": 420, "RANKED_FLEX_SR": 440}


class _ApexPage(RiotModel):
    """`ApexLeague` con las entradas sin validar, para validarlas una por una."""

    tier: str
    queue: str
    entries: list[JsonValue]


class TierIndex:
    """`(plataforma, cola, puuid)` -> fotos `(fecha, tier)`."""

    def __init__(self) -> None:
        self._seen: dict[tuple[Platform, int, str], list[tuple[datetime, str]]] = defaultdict(list)

    def add(self, platform: Platform, queue: str, puuid: str, taken: datetime, tier: str) -> None:
        queue_id = QUEUE_IDS.get(queue)
        if queue_id is not None:
            self._seen[platform, queue_id, puuid].append((taken, tier))

    def lookup(
        self, platform: Platform, queue_id: int, puuid: str, played: datetime
    ) -> tuple[str | None, float | None]:
        """`(tier, días de diferencia)`, o `(None, None)` si no hay foto a menos de 14 días."""
        photos = self._seen.get((platform, queue_id, puuid))
        if not photos:
            return None, None
        gap, tier = min((abs(taken - played), tier) for taken, tier in photos)
        if gap > MAX_GAP:
            return None, None
        return tier, gap / timedelta(days=1)


def load_tiers(data_dir: Path) -> TierIndex:
    """Lee las fotos de `raw/`. Una entrada mala no arrastra a las demás de su página."""
    index = TierIndex()
    skipped = 0
    for platform in Platform:
        entries = data_dir / "raw" / RawKind.LEAGUE_ENTRIES.value / platform.value
        for path in sorted(entries.glob("*.json.gz")):
            try:
                page = load_raw(path.read_bytes(), RawRecord[list[JsonValue]])
            except ValueError:
                skipped += 1
                continue
            for item in page.payload:
                try:
                    entry = LeagueEntry.model_validate(item)
                except ValidationError:
                    skipped += 1
                    continue
                index.add(platform, entry.queue_type, entry.puuid, page.fetched_at, entry.tier)

        apex = data_dir / "raw" / RawKind.LEAGUE_APEX.value / platform.value
        for path in sorted(apex.glob("*.json.gz")):
            try:
                record = load_raw(path.read_bytes(), RawRecord[_ApexPage])
            except ValueError:
                skipped += 1
                continue
            league = record.payload
            for item in league.entries:
                try:
                    player = ApexLeagueItem.model_validate(item)
                except ValidationError:
                    skipped += 1
                    continue
                index.add(platform, league.queue, player.puuid, record.fetched_at, league.tier)

    if skipped:
        logger.warning("league-v4: %d entradas o archivos ilegibles.", skipped)
    return index
