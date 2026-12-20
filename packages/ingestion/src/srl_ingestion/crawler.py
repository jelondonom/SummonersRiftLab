"""Crawler: jugadores -> IDs -> `match` + `timeline` (ADR 0002 §6).

Cortarlo en cualquier momento es seguro: nada se descarga dos veces.
"""

import hashlib
import logging
import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from srl_riot_client import (
    RankedQueue,
    RiotClient,
    RiotNotFoundError,
    RiotRequestError,
    RiotUnavailableError,
)
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind

from srl_ingestion.players import Ladder
from srl_ingestion.state import CrawlerState
from srl_ingestion.storage import Storage, UnwritableDocumentError
from srl_ingestion.validation import Validation

MAX_CONSECUTIVE_FAILURES = 20
MATCHES_PER_PLAYER = 10  # descargas entre una búsqueda y la siguiente
DEFAULT_WINDOW = timedelta(days=14)  # el elo de una foto solo vale 14 días (ADR 0003)
SCAN_OVERLAP = timedelta(hours=2)  # partidas en curso al buscar
PAGE_SIZE = 100
_MATCH_ID = re.compile(r"(LA1|LA2)_[0-9]+")

log = logging.getLogger(__name__)


class FormatChangedError(RuntimeError):
    """Demasiados documentos seguidos sin validar: Riot probablemente cambió el formato."""


@dataclass(frozen=True, slots=True)
class CrawlConfig:
    """Qué descargar."""

    platforms: tuple[Platform, ...] = (Platform.LAN, Platform.LAS)
    queues: tuple[RankedQueue, ...] = (RankedQueue.SOLO, RankedQueue.FLEX)
    since: datetime | None = None  # None: los últimos 14 días
    max_matches: int | None = None  # total de partidas completas en disco
    max_pages: int | None = None  # páginas de league por división


@dataclass(slots=True)
class CrawlReport:
    """Solo conteos."""

    complete_matches: int = 0  # en disco al terminar
    downloaded: int = 0  # completadas en esta ejecución
    players_scanned: int = 0
    quarantined: int = 0  # documentos
    invalid_entries: int = 0  # entradas de league
    skipped: int = 0  # partidas que no se volverán a pedir
    unavailable: int = 0  # fallos temporales; quedan pendientes


@dataclass(slots=True)
class _Track:
    platform: Platform
    queue: RankedQueue
    players: Iterator[str]


@dataclass(slots=True)
class Crawler:
    client: RiotClient
    data_dir: Path
    config: CrawlConfig = field(default_factory=CrawlConfig)
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    report: CrawlReport = field(default_factory=CrawlReport)
    _storage: Storage = field(init=False)
    _failures: Counter[RawKind] = field(default_factory=Counter)  # seguidos, por tipo
    _unavailable: set[str] = field(default_factory=set)  # no insistir en esta ejecución

    def __post_init__(self) -> None:
        self._storage = Storage(self.data_dir)

    async def run(self) -> CrawlReport:
        """Recorre a todos los jugadores una vez, o hasta `max_matches`."""
        since = self.config.since or self.now() - DEFAULT_WINDOW
        with CrawlerState(self.data_dir) as state:
            self.report.complete_matches = len(self._storage.complete_matches())
            if self._finished():
                return self.report
            tracks = await self._tracks(state)
            while tracks and not self._finished():
                for track in list(tracks):
                    puuid = next(track.players, None)
                    if puuid is None:
                        tracks.remove(track)
                        continue
                    if self._finished():
                        break
                    await self._scan(state, track, puuid, since)
                    await self._download_pending(state, track.platform)
            for platform in self.config.platforms:  # lo que quedó en cola
                while await self._download_pending(state, platform):
                    pass
        return self.report

    def _finished(self) -> bool:
        limit = self.config.max_matches
        return limit is not None and self.report.complete_matches >= limit

    async def _tracks(self, state: CrawlerState) -> list[_Track]:
        """Jugadores de cada plataforma y cola. Primero los que nunca se han buscado."""
        ladder = Ladder(
            self.client, self._storage, self._record, self.now().date(), self.config.max_pages
        )
        tracks = []
        for queue in self.config.queues:
            for platform in self.config.platforms:
                players = await ladder.players(platform, queue)
                log.info("%s %s: %d jugadores", platform, queue, len(players))

                def order(
                    puuid: str, platform: Platform = platform, queue: RankedQueue = queue
                ) -> tuple[float, bytes]:
                    scanned = state.scanned_until(platform, queue, puuid)
                    # El hash mezcla los tiers y es estable entre ejecuciones
                    return (
                        scanned.timestamp() if scanned else 0.0,
                        hashlib.sha256(puuid.encode()).digest(),
                    )

                tracks.append(_Track(platform, queue, iter(sorted(players, key=order))))
        return tracks

    async def _scan(self, state: CrawlerState, track: _Track, puuid: str, since: datetime) -> None:
        """Pide todos los IDs nuevos de un jugador y los encola."""
        started = self.now()
        previous = state.scanned_until(track.platform, track.queue, puuid)
        start_time = max(since, previous) if previous else since
        found: list[str] = []
        start = 0
        try:
            while True:
                page = await self.client.get_match_ids(
                    track.platform,
                    puuid,
                    track.queue,
                    start_time=start_time,
                    start=start,
                    count=PAGE_SIZE,
                )
                found += page
                if len(page) < PAGE_SIZE:
                    break
                start += PAGE_SIZE
        except RiotUnavailableError as error:
            self.report.unavailable += 1
            log.warning("búsqueda pendiente (%s)", error)
            return
        except (RiotNotFoundError, RiotRequestError) as error:
            log.warning("jugador omitido (%s)", error)
            return
        wanted = [i for i in found if _MATCH_ID.fullmatch(i) and not self._downloaded(i)]
        state.record_scan(track.platform, track.queue, puuid, wanted, started - SCAN_OVERLAP)
        self.report.players_scanned += 1

    def _downloaded(self, match_id: str) -> bool:
        platform = Platform(match_id[:3].lower())
        return all(
            self._storage.exists(kind, platform, match_id)
            for kind in (RawKind.MATCH, RawKind.TIMELINE)
        )

    async def _download_pending(self, state: CrawlerState, platform: Platform) -> bool:
        """Descarga hasta `MATCHES_PER_PLAYER` pendientes. False si no quedaba ninguna."""
        if self._finished():
            return False
        batch = state.pending(platform, MATCHES_PER_PLAYER, self._unavailable)
        for match_id in batch:
            if self._finished():
                break
            await self._download(state, platform, match_id)
        return bool(batch)

    async def _download(self, state: CrawlerState, platform: Platform, match_id: str) -> None:
        """Pide solo lo que falta de una partida."""
        downloads = (
            (RawKind.MATCH, self.client.get_match),
            (RawKind.TIMELINE, self.client.get_timeline),
        )
        fetched = False
        for kind, fetch in downloads:
            if self._storage.exists(kind, platform, match_id):
                continue
            try:
                payload = await fetch(match_id)
            except (RiotNotFoundError, RiotRequestError) as error:
                state.skip(match_id, str(error))
                self.report.skipped += 1
                log.warning("partida omitida (%s)", error)
                return
            except RiotUnavailableError as error:
                self._unavailable.add(match_id)
                self.report.unavailable += 1
                log.warning("partida pendiente (%s)", error)
                return
            try:
                result = self._storage.save(
                    kind, platform, match_id, payload.data, payload.fetched_at
                )
            except UnwritableDocumentError:
                # Pedirla otra vez daría lo mismo y frenaría la descarga (H-21)
                state.skip(match_id, "no se puede guardar")
                self.report.skipped += 1
                log.warning("partida omitida (%s no se puede guardar)", kind)
                self._count_failure(kind, failed=True)
                return
            fetched = True
            self._record(kind, result)
        state.done(match_id)
        stored = (RawKind.MATCH, RawKind.TIMELINE)
        if fetched and all(
            self._storage.path("raw", kind, platform, match_id).exists() for kind in stored
        ):
            self.report.downloaded += 1
            self.report.complete_matches += 1
            if self.report.downloaded % 100 == 0:
                log.info("partidas completas: %d", self.report.complete_matches)

    def _record(self, kind: RawKind, result: Validation) -> None:
        """Cuenta un documento guardado y corta si el formato parece haber cambiado."""
        if result.errors:
            log.warning("%s no cumple el modelo: %s", kind, dict(result.errors))
        if result.quarantine:
            self.report.quarantined += 1
        else:
            self.report.invalid_entries += result.invalid
        self._count_failure(kind, result.failed)

    def _count_failure(self, kind: RawKind, failed: bool) -> None:
        # Se cuenta por tipo: si no, un `match` bueno taparía los `timeline` rotos
        self._failures[kind] = self._failures[kind] + 1 if failed else 0
        if self._failures[kind] >= MAX_CONSECUTIVE_FAILURES:
            raise FormatChangedError(
                f"{MAX_CONSECUTIVE_FAILURES} documentos de {kind} seguidos sin validar: "
                "corrige el modelo, ejecuta `revalidate` y reanuda"
            )
