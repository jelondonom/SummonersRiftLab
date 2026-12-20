"""Lo que devuelve `RiotClient` entra en el contrato del crudo (CT-15 a CT-17). Sin red."""

import asyncio
import logging
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from srl_riot_client import (
    ApexTier,
    Division,
    RankedQueue,
    RateLimiter,
    RiotClient,
    RiotError,
    RiotSettings,
    Tier,
)
from srl_riot_client import Platform as ClientPlatform
from srl_schemas.account import Account
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind

pytestmark = pytest.mark.anyio

KEY = "canary-key-no-real"
CANARIES = (KEY, "canary-puuid", "canary-name", "canary-tag", "riotgames.com")


class Clock:
    """Tiempo virtual: `sleep` avanza el reloj sin esperar."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(0)
        self.now += seconds


def _client(
    handler: Callable[[httpx.Request], httpx.Response],
    clock: Clock | None = None,
    limits: dict[int, int] | None = None,
) -> RiotClient:
    clock = clock or Clock()
    limiter = RateLimiter(limits or {1: 20}, clock=clock, sleep=clock.sleep)
    settings = RiotSettings(riot_api_key=SecretStr(KEY), _env_file=None)  # type: ignore[call-arg]
    return RiotClient(settings, limiter=limiter, transport=httpx.MockTransport(handler))


def test_client_and_schemas_speak_of_the_same_platforms_and_queues() -> None:
    assert {p.value for p in ClientPlatform} == {p.value for p in Platform}
    assert {(q.value, q.queue_id) for q in RankedQueue} == {
        ("RANKED_SOLO_5x5", 420),
        ("RANKED_FLEX_SR", 440),
    }


@pytest.mark.parametrize("platform", list(Platform))
async def test_every_download_fits_the_raw_contract(  # CT-15
    platform: Platform,
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
) -> None:
    def riot(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/ids"):
            return httpx.Response(200, json=["LA1_1"])
        if path.endswith("/timeline"):
            kind = RawKind.TIMELINE
        elif "masterleagues" in path:
            kind = RawKind.LEAGUE_APEX
        elif "/entries/" in path:
            kind = RawKind.LEAGUE_ENTRIES
        else:
            kind = RawKind.MATCH
        return httpx.Response(200, json=payload(kind))

    async with _client(riot) as client:
        # El ID que devuelve la búsqueda sirve tal cual para pedir la partida y nombrar el archivo
        [match_id] = await client.get_match_ids(platform, "puuid-1", RankedQueue.SOLO)
        downloads = {
            RawKind.MATCH: await client.get_match(match_id),
            RawKind.TIMELINE: await client.get_timeline(match_id),
            RawKind.LEAGUE_ENTRIES: await client.get_league_entries(
                platform, RankedQueue.SOLO, Tier.EMERALD, Division.II
            ),
            RawKind.LEAGUE_APEX: await client.get_apex_league(
                platform, RankedQueue.SOLO, ApexTier.MASTER
            ),
        }

    for kind, download in downloads.items():
        path = deliver(
            kind, download.data, platform=platform, key=match_id, fetched_at=download.fetched_at
        )
        record = consume(kind, path)
        assert record.platform is platform
        assert record.fetched_at == download.fetched_at


async def test_account_response_fits_its_model() -> None:  # CT-15: no se guarda en disco
    body = {"puuid": "puuid-1", "gameName": "Inventado", "tagLine": "XXX"}
    async with _client(lambda request: httpx.Response(200, json=body)) as client:
        download = await client.get_account_by_riot_id(Platform.LAN, "Inventado", "XXX")

    assert Account.model_validate(download.data).puuid == "puuid-1"


def _raise(error: Exception) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    return handler


def _reply(status: int, content: bytes = b"") -> Callable[[httpx.Request], httpx.Response]:
    return lambda request: httpx.Response(status, content=content, headers={"Retry-After": "1"})


@pytest.mark.parametrize(
    "handler",
    [
        _reply(400),
        _reply(401),
        _reply(404),
        _reply(429),
        _reply(503),
        _reply(200, b"canary-puuid"),
        _raise(httpx.ReadTimeout("canary-puuid")),
        _raise(httpx.ConnectError("canary-name")),
    ],
    ids=["400", "401", "404", "429", "503", "ilegible", "timeout", "red"],
)
async def test_errors_never_carry_key_or_identity(  # CT-16
    handler: Callable[[httpx.Request], httpx.Response], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    async with _client(handler) as client:
        for call in (
            client.get_match_ids(Platform.LAN, "canary-puuid", RankedQueue.SOLO),
            client.get_account_by_riot_id(Platform.LAN, "canary-name", "canary-tag"),
        ):
            with pytest.raises(RiotError) as caught:
                await call
            text = "".join(traceback.format_exception(caught.value)) + repr(caught.value)
            assert not [secret for secret in CANARIES if secret in text + caplog.text]


async def test_lan_and_las_share_only_the_americas_quota() -> None:  # CT-17
    clock = Clock()
    ok = _reply(200, b"[]")
    async with _client(ok, clock, limits={1: 1}) as client:
        start = clock.now
        for platform in Platform:  # league-v4: un host por plataforma
            await client.get_league_entries(platform, RankedQueue.SOLO, Tier.EMERALD, Division.I)
        assert clock.now == start

        await client.get_match("LA1_1")
        await client.get_match("LA2_1")  # match-v5: mismo host, mismo cupo
        assert clock.now > start
