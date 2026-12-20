"""`state/ingestion.sqlite` (ADR 0002 §6). Solo evita repetir búsquedas.

Modo exclusivo: un segundo proceso falla al abrir, en vez de gastar el cupo.
"""

import sqlite3
from collections.abc import Collection, Iterable
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Self

from srl_schemas.platform import Platform

_SCHEMA = """
CREATE TABLE IF NOT EXISTS player_scan (
    platform TEXT NOT NULL,
    queue TEXT NOT NULL,
    puuid TEXT NOT NULL,
    scanned_until INTEGER NOT NULL,
    PRIMARY KEY (platform, queue, puuid)
);
CREATE TABLE IF NOT EXISTS match_queue (
    match_id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('pending', 'skipped')),
    reason TEXT
);
"""


class AlreadyRunningError(RuntimeError):
    """Otro proceso (crawler o revalidate) tiene el estado abierto."""


class CrawlerState:
    """Jugadores ya buscados y partidas pendientes."""

    def __init__(self, data_dir: Path) -> None:
        folder = data_dir / "state"
        folder.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(folder / "ingestion.sqlite", timeout=0, isolation_level=None)
        try:
            self._db.execute("PRAGMA locking_mode=EXCLUSIVE")
            self._db.execute("BEGIN EXCLUSIVE")  # toma el candado; no se suelta hasta cerrar
            self._db.execute("COMMIT")
            self._db.executescript(_SCHEMA)
        except sqlite3.OperationalError:
            self._db.close()
            raise AlreadyRunningError("ya hay otro proceso usando esta carpeta de datos") from None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._db.close()

    def scanned_until(self, platform: Platform, queue: str, puuid: str) -> datetime | None:
        row = self._db.execute(
            "SELECT scanned_until FROM player_scan WHERE platform=? AND queue=? AND puuid=?",
            (platform.value, queue, puuid),
        ).fetchone()
        return datetime.fromtimestamp(row[0], UTC) if row else None

    def record_scan(
        self,
        platform: Platform,
        queue: str,
        puuid: str,
        match_ids: Iterable[str],
        scanned_until: datetime,
    ) -> None:
        """IDs encontrados y marca del jugador en la misma transacción.

        Una partida ya omitida sigue omitida.
        """
        with self._db:
            self._db.execute("BEGIN")
            self._db.executemany(
                "INSERT OR IGNORE INTO match_queue (match_id, status) VALUES (?, 'pending')",
                [(match_id,) for match_id in match_ids],
            )
            self._db.execute(
                "INSERT OR REPLACE INTO player_scan VALUES (?, ?, ?, ?)",
                (platform.value, queue, puuid, int(scanned_until.timestamp())),
            )

    def pending(self, platform: Platform, limit: int, exclude: Collection[str] = ()) -> list[str]:
        """Pendientes de una plataforma, las más recién encontradas primero.

        Así un piloto corto reparte las partidas entre muchos jugadores.
        """
        rows = self._db.execute(
            "SELECT match_id FROM match_queue "
            "WHERE status='pending' AND match_id LIKE ? ESCAPE '!' ORDER BY rowid DESC LIMIT ?",
            (f"{platform.value.upper()}!_%", limit + len(exclude)),
        ).fetchall()
        return [row[0] for row in rows if row[0] not in exclude][:limit]

    def done(self, match_id: str) -> None:
        """Sale de la cola: el archivo en disco es la prueba."""
        self._db.execute("DELETE FROM match_queue WHERE match_id=?", (match_id,))

    def skip(self, match_id: str, reason: str) -> None:
        """No se vuelve a pedir (p. ej. un 404)."""
        self._db.execute(
            "UPDATE match_queue SET status='skipped', reason=? WHERE match_id=?",
            (reason, match_id),
        )
