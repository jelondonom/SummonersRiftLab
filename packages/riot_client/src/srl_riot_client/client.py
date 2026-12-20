"""Cliente async de Riot API (ADR 0002 §4).

Transporte puro: autentica, limita, reintenta y devuelve JSON crudo.
No valida contra modelos ni escribe archivos.
"""

import asyncio
import logging
import math
import re
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import TracebackType
from typing import Self
from urllib.parse import quote

import httpx
from pydantic import JsonValue

from srl_riot_client.errors import (
    RiotAuthError,
    RiotError,
    RiotNotFoundError,
    RiotRateLimitError,
    RiotRequestError,
    RiotServerError,
    RiotTimeoutError,
    RiotUnavailableError,
)
from srl_riot_client.limiter import RateLimiter
from srl_riot_client.params import ApexTier, Division, RankedQueue, Tier
from srl_riot_client.routing import Platform, platform_url, regional_url
from srl_riot_client.settings import RiotSettings

MAX_ATTEMPTS = 5
TIMEOUT_SECONDS = 10.0
BACKOFF_BASE_SECONDS = 1.0
BACKOFF_CAP_SECONDS = 60.0

_MATCH_ID = re.compile(r"(LA1|LA2)_[0-9]+")
_PUUID = re.compile(r"[A-Za-z0-9_-]+")
_random = secrets.SystemRandom()


@dataclass(frozen=True, slots=True)
class RiotPayload:
    """Respuesta de Riot."""

    data: JsonValue = field(repr=False)  # sin redactar: fuera del repr para no filtrar PUUID
    fetched_at: datetime  # con zona horaria UTC


def _backoff(attempt: int) -> float:
    """Backoff exponencial con jitter completo."""
    return _random.uniform(0, min(BACKOFF_CAP_SECONDS, BACKOFF_BASE_SECONDS * 2 ** (attempt - 1)))


def _retry_after(response: httpx.Response) -> float | None:
    """Segundos de `Retry-After`, o None si falta o no es un número válido."""
    try:
        seconds = float(response.headers.get("Retry-After", ""))
    except ValueError:
        return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


def _fatal_error(method: str, status: int) -> RiotError:
    """Error para una respuesta que no se reintenta."""
    if status in (401, 403):
        return RiotAuthError(method, status)
    if status == 404:
        return RiotNotFoundError(method, status)
    return RiotRequestError(method, status)


def _segment(value: str) -> str:
    """Codifica un trozo de ruta. `.` y `..` cambiarían el endpoint."""
    if value in ("", ".", ".."):
        raise ValueError("Valor no válido para la URL")
    return quote(value, safe="")


def _epoch_seconds(moment: datetime) -> int:
    if moment.tzinfo is None:
        raise ValueError("La fecha debe tener zona horaria")
    return int(moment.timestamp())


class RiotClient:
    """Una sola instancia por proceso: atiende LAN y LAS y comparte el limitador."""

    def __init__(
        self,
        settings: RiotSettings,
        *,
        limiter: RateLimiter | None = None,
        transport: httpx.AsyncBaseTransport | None = None,  # tests: httpx.MockTransport
    ) -> None:
        # En INFO/DEBUG, httpx escribe la URL completa, que incluye PUUID o nombre
        for name in ("httpx", "httpcore"):
            logging.getLogger(name).setLevel(logging.WARNING)
        self._limiter = limiter or RateLimiter(
            {1: settings.requests_per_second, 120: settings.requests_per_two_minutes}
        )
        self._http = httpx.AsyncClient(
            headers={"X-Riot-Token": settings.riot_api_key.get_secret_value()},
            timeout=TIMEOUT_SECONDS,
            follow_redirects=False,  # una redirección se llevaría la key a otro host
            transport=transport,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._http.aclose()

    # ---------- league-v4, host de plataforma ----------

    async def get_league_entries(
        self,
        platform: Platform,
        queue: RankedQueue,
        tier: Tier,
        division: Division,
        page: int = 1,
    ) -> RiotPayload:
        """Una página. Una lista vacía significa que no hay más."""
        if page < 1:
            raise ValueError("page empieza en 1")
        url = f"{platform_url(platform)}/lol/league/v4/entries/{queue}/{tier}/{division}"
        return await self._get("league-v4.entries", url, {"page": page})

    async def get_apex_league(
        self, platform: Platform, queue: RankedQueue, tier: ApexTier
    ) -> RiotPayload:
        """Liga completa de Master, Grandmaster o Challenger."""
        name = f"{tier.value.lower()}leagues"
        url = f"{platform_url(platform)}/lol/league/v4/{name}/by-queue/{queue}"
        return await self._get(f"league-v4.{name}", url)  # cada una tiene su límite de método

    # ---------- match-v5, host regional ----------

    async def get_match_ids(
        self,
        platform: Platform,
        puuid: str,
        queue: RankedQueue,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        start: int = 0,
        count: int = 100,
    ) -> list[str]:
        """`start_time` y `end_time` se envían como epoch en segundos. `count` de 1 a 100."""
        if not _PUUID.fullmatch(puuid):
            raise ValueError("puuid con formato no válido")
        if start < 0 or not 1 <= count <= 100:
            raise ValueError("start debe ser >= 0 y count estar entre 1 y 100")
        params: dict[str, str | int] = {"queue": queue.queue_id, "start": start, "count": count}
        if start_time is not None:
            params["startTime"] = _epoch_seconds(start_time)
        if end_time is not None:
            params["endTime"] = _epoch_seconds(end_time)
        method = "match-v5.ids"
        url = f"{regional_url(platform)}/lol/match/v5/matches/by-puuid/{puuid}/ids"
        data = (await self._get(method, url, params)).data
        if not isinstance(data, list):
            raise RiotUnavailableError(method, 200)
        ids = [item for item in data if isinstance(item, str)]
        if len(ids) != len(data):
            raise RiotUnavailableError(method, 200)
        return ids

    async def get_match(self, match_id: str) -> RiotPayload:
        """La región sale del prefijo (`LA1_`, `LA2_`). Otro prefijo: ValueError."""
        return await self._get("match-v5.match", self._match_url(match_id))

    async def get_timeline(self, match_id: str) -> RiotPayload:
        """Timeline de la partida."""
        return await self._get("match-v5.timeline", f"{self._match_url(match_id)}/timeline")

    # ---------- account-v1, host regional ----------

    async def get_account_by_riot_id(
        self, platform: Platform, game_name: str, tag_line: str
    ) -> RiotPayload:
        """Nombre y tag se codifican para la URL (espacios, `/`, tildes)."""
        url = (
            f"{regional_url(platform)}/riot/account/v1/accounts/by-riot-id/"
            f"{_segment(game_name)}/{_segment(tag_line)}"
        )
        return await self._get("account-v1.by-riot-id", url)

    # ---------- transporte ----------

    def _match_url(self, match_id: str) -> str:
        found = _MATCH_ID.fullmatch(match_id)
        if not found:
            raise ValueError("match_id con formato no válido")
        platform = Platform(found.group(1).lower())
        return f"{regional_url(platform)}/lol/match/v5/matches/{match_id}"

    async def _get(
        self, method: str, url: str, params: dict[str, str | int] | None = None
    ) -> RiotPayload:
        """GET con límite de tasa y reintentos.

        Los errores se lanzan fuera de los `except` y con `from None`: la excepción de
        httpx lleva la URL (con PUUID o nombre) y no debe quedar encadenada.
        """
        host = httpx.URL(url).host
        for attempt in range(1, MAX_ATTEMPTS + 1):
            await self._limiter.acquire(host, method)
            error: RiotError
            rate_limited = False
            try:
                # El timeout de httpx es por operación; este acota el intento entero.
                # La espera de `acquire` queda fuera: no cuenta como respuesta lenta.
                async with asyncio.timeout(TIMEOUT_SECONDS):
                    response = await self._http.get(url, params=params)
            except (TimeoutError, httpx.TimeoutException):
                error = RiotTimeoutError(method)
            except httpx.HTTPError:
                error = RiotUnavailableError(method)
            else:
                self._limiter.update_limits(host, method, response.headers)
                status = response.status_code
                if status == 200:
                    try:
                        return RiotPayload(data=response.json(), fetched_at=datetime.now(UTC))
                    except ValueError:  # JSON o codificación ilegible
                        error = RiotUnavailableError(method, status)
                elif status == 429:
                    self._block(host, method, response, attempt)
                    error = RiotRateLimitError(method, status)
                    rate_limited = True
                elif status >= 500:
                    error = RiotServerError(method, status)
                else:
                    raise _fatal_error(method, status)
            if attempt == MAX_ATTEMPTS:
                break
            if not rate_limited:  # tras un 429 ya espera `acquire`
                await self._limiter.pause(_backoff(attempt))
        raise error from None

    def _block(self, host: str, method: str, response: httpx.Response, attempt: int) -> None:
        """Pausa lo que indique un 429. `Retry-After` manda y no se recorta."""
        seconds = _retry_after(response)
        if seconds is None:  # 429 del servicio interno de Riot
            seconds = _backoff(attempt)
        whole_host = response.headers.get("X-Rate-Limit-Type") == "application"
        self._limiter.block(host, None if whole_host else method, seconds)
