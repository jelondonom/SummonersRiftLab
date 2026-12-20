"""Riot simulado y sintético. Sin red, sin esperas, sin `.env` y sin datos reales."""

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from srl_ingestion.crawler import CrawlConfig, Crawler, CrawlReport
from srl_riot_client import RankedQueue, RateLimiter, RiotClient, RiotSettings
from srl_schemas.platform import Platform

CANARY_KEY = "canary-key-no-real"
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


class Cut(BaseException):
    """Corte brusco del proceso (apagón, Ctrl+C) en mitad de una petición."""


def match_doc(match_id: str, **info: Any) -> dict[str, Any]:
    participants = [
        {
            "participantId": number,
            "puuid": f"puuid-{number}",
            "teamId": 100,
            "championId": number,
            "championName": "Campeon",
            "win": True,
            "gameEndedInEarlySurrender": False,
            "timePlayed": 1800,
            "champLevel": 16,
            "teamPosition": "TOP",
            "champExperience": 1,
            "kills": 1,
            "deaths": 1,
            "assists": 1,
            "goldEarned": 1,
            "totalMinionsKilled": 1,
            "neutralMinionsKilled": 1,
            "totalDamageDealtToChampions": 1,
            **{f"item{slot}": 0 for slot in range(7)},
            "perks": {"statPerks": {"offense": 1, "flex": 1, "defense": 1}, "styles": []},
            "riotIdGameName": "canary-name",
            "challenges": {"kda": 5.0},
        }
        for number in (1, 2)
    ]
    return {
        "metadata": {"matchId": match_id, "participants": ["puuid-1", "puuid-2"]},
        "info": {
            "platformId": match_id[:3],
            "queueId": 420,
            "gameVersion": "16.24.712.1234",
            "gameStartTimestamp": 1_797_000_000_000,
            "gameDuration": 1800,
            "participants": participants,
            **info,
        },
    }


def timeline_doc(match_id: str) -> dict[str, Any]:
    frame = {
        "participantId": 1,
        "level": 2,
        "totalGold": 1,
        "currentGold": 1,
        "xp": 1,
        "minionsKilled": 1,
        "jungleMinionsKilled": 1,
        "championStats": {
            "healthMax": 700,
            "abilityPower": 1,
            "armor": 1,
            "attackDamage": 1,
            "attackSpeed": 1,
            "magicResist": 1,
        },
        "damageStats": {"totalDamageDoneToChampions": 1},
    }
    return {
        "metadata": {"matchId": match_id},
        "info": {
            "frameInterval": 60000,
            "frames": [{"timestamp": 0, "participantFrames": {"1": frame}, "events": []}],
        },
    }


def entry(puuid: str, **extra: Any) -> dict[str, Any]:
    return {
        "puuid": puuid,
        "queueType": "RANKED_SOLO_5x5",
        "tier": "EMERALD",
        "rank": "I",
        "summonerId": "canary-summoner",
        **extra,
    }


class FakeRiot:
    """Riot y Data Dragon en memoria. `overrides` cambia la respuesta de una ruta."""

    def __init__(self) -> None:
        # Jugadores de Emerald I por plataforma; el resto de la escalera está vacía
        self.ladder: dict[str, list[dict[str, Any]]] = {
            "la1": [entry("puuid-lan")],
            "la2": [entry("puuid-las")],
        }
        self.ids: dict[str, list[str]] = {
            "puuid-lan": ["LA1_1", "LA1_2", "LA1_3"],
            "puuid-las": ["LA2_1", "LA2_2"],
        }
        self.overrides: dict[str, Callable[[httpx.Request], httpx.Response]] = {}
        self.requests: list[httpx.Request] = []
        self.answered: Counter[str] = Counter()  # ruta -> respuestas 200
        self.cut_after: int | None = None  # corta al llegar a esta petición

    def paths(self, fragment: str) -> list[str]:
        return [r.url.path for r in self.requests if fragment in r.url.path]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.cut_after is not None and len(self.requests) >= self.cut_after:
            raise Cut
        self.requests.append(request)
        path = request.url.path
        for fragment, handler in self.overrides.items():
            if path.endswith(fragment):
                response = handler(request)
                break
        else:
            response = self._default(request)
        if response.status_code == 200:
            self.answered[path] += 1
        return response

    def _default(self, request: httpx.Request) -> httpx.Response:
        path, host = request.url.path, request.url.host.split(".")[0]
        parts = path.split("/")
        if "leagues/by-queue" in path:
            tier = parts[4].removesuffix("leagues").upper()
            return httpx.Response(200, json={"tier": tier, "queue": parts[-1], "entries": []})
        if "/entries/" in path:
            first = path.endswith("/EMERALD/I") and request.url.params["page"] == "1"
            return httpx.Response(200, json=self.ladder[host] if first else [])
        if path.endswith("/ids"):
            start = int(request.url.params["start"])
            ids = self.ids.get(parts[-2], [])
            return httpx.Response(200, json=ids[start : start + 100])
        if path.endswith("/timeline"):
            return httpx.Response(200, json=timeline_doc(parts[-2]))
        if "/matches/" in path:
            return httpx.Response(200, json=match_doc(parts[-1]))
        return httpx.Response(404)


async def _no_wait(seconds: float) -> None:
    await asyncio.sleep(0)


def make_client(riot: FakeRiot) -> RiotClient:
    settings = RiotSettings(riot_api_key=SecretStr(CANARY_KEY), _env_file=None)  # type: ignore[call-arg]
    # Límites enormes: aquí no se prueba el limitador
    limiter = RateLimiter({1: 10**6}, margin=0, sleep=_no_wait)
    return RiotClient(settings, limiter=limiter, transport=httpx.MockTransport(riot))


CrawlFn = Callable[..., Awaitable[CrawlReport]]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def riot() -> FakeRiot:
    return FakeRiot()


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def crawl(riot: FakeRiot, data_dir: Path) -> CrawlFn:
    """Ejecuta el crawler. Por defecto, solo la cola SOLO."""

    async def run(now: datetime = NOW, **config: Any) -> CrawlReport:
        config.setdefault("queues", (RankedQueue.SOLO,))
        config.setdefault("platforms", (Platform.LAN, Platform.LAS))
        async with make_client(riot) as client:
            crawler = Crawler(client, data_dir, CrawlConfig(**config), now=lambda: now)
            return await crawler.run()

    return run


@pytest.fixture
def docs() -> Any:
    """Constructores de documentos sintéticos (los tests no se importan entre sí)."""

    class Docs:
        match = staticmethod(match_doc)
        timeline = staticmethod(timeline_doc)
        entry = staticmethod(entry)
        cut = Cut
        now = NOW
        key = CANARY_KEY

    return Docs
