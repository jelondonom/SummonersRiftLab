"""Fotos de league-v4 (Emerald+). De ellas salen los PUUID y, después, el elo."""

import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from functools import partial

from srl_riot_client import (
    ApexTier,
    Division,
    RankedQueue,
    RiotClient,
    RiotNotFoundError,
    RiotPayload,
    RiotRequestError,
    RiotUnavailableError,
    Tier,
)
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind

from srl_ingestion.storage import Storage, UnwritableDocumentError
from srl_ingestion.validation import Validation

TIERS = (Tier.EMERALD, Tier.DIAMOND)
_PUUID = re.compile(r"[A-Za-z0-9_-]+")

log = logging.getLogger(__name__)

# Se llama con el resultado de cada documento nuevo, para contar y cortar
OnSaved = Callable[[RawKind, Validation], None]


@dataclass(slots=True)
class Ladder:
    """Toma una foto por día. Si la del día ya está en disco, se relee sin pedirla."""

    client: RiotClient
    storage: Storage
    on_saved: OnSaved
    day: date
    max_pages: int | None = None  # por división; None: hasta la página vacía

    async def players(self, platform: Platform, queue: RankedQueue) -> set[str]:
        """PUUID de Emerald+ de una plataforma y cola."""
        found: set[str] = set()
        for apex in ApexTier:
            page = await self._snapshot(
                RawKind.LEAGUE_APEX,
                platform,
                f"{self.day}_{queue}_{apex}",
                partial(self.client.get_apex_league, platform, queue, apex),
            )
            found.update(page.puuids if page else ())
        for tier in TIERS:
            for division in Division:
                found |= await self._division(platform, queue, tier, division)
        return {puuid for puuid in found if _PUUID.fullmatch(puuid)}

    async def _division(
        self, platform: Platform, queue: RankedQueue, tier: Tier, division: Division
    ) -> set[str]:
        found: set[str] = set()
        number = 1
        while self.max_pages is None or number <= self.max_pages:
            page = await self._snapshot(
                RawKind.LEAGUE_ENTRIES,
                platform,
                f"{self.day}_{queue}_{tier}_{division}_p{number:04d}",
                partial(self.client.get_league_entries, platform, queue, tier, division, number),
            )
            if page is None or page.items == 0:  # fallo, cuarentena o no hay más
                break
            found.update(page.puuids)
            number += 1
        return found

    async def _snapshot(
        self,
        kind: RawKind,
        platform: Platform,
        key: str,
        fetch: Callable[[], Awaitable[RiotPayload]],
    ) -> Validation | None:
        """Un documento de league. None si no hay nada que leer."""
        if self.storage.exists(kind, platform, key):
            return self.storage.read(kind, platform, key)
        try:
            payload = await fetch()
        except (RiotNotFoundError, RiotRequestError, RiotUnavailableError) as error:
            log.warning("foto de league omitida (%s)", error)
            return None
        try:
            result = self.storage.save(kind, platform, key, payload.data, payload.fetched_at)
        except UnwritableDocumentError:
            log.warning("foto de league omitida (%s no se puede guardar)", kind)
            # Sin jugadores, pero con su tamaño: la paginación sigue
            return Validation(items=len(payload.data) if isinstance(payload.data, list) else 0)
        self.on_saved(kind, result)
        return None if result.quarantine else result
