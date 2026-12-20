"""Tests del cliente con `httpx.MockTransport`. Ninguno llama a Riot."""

import asyncio
import logging
import time
import traceback
from datetime import UTC, datetime

import httpx
import pytest
from pydantic import SecretStr, ValidationError
from srl_riot_client import (
    ApexTier,
    Division,
    Platform,
    RankedQueue,
    RateLimiter,
    RiotAuthError,
    RiotClient,
    RiotNotFoundError,
    RiotRateLimitError,
    RiotRequestError,
    RiotServerError,
    RiotSettings,
    RiotTimeoutError,
    RiotUnavailableError,
    Tier,
)
from srl_riot_client import client as client_module

pytestmark = pytest.mark.anyio

CANARY_KEY = "canary-key-no-real"
LAN = Platform.LAN
SOLO = RankedQueue.SOLO


@pytest.fixture
def max_jitter(monkeypatch: pytest.MonkeyPatch) -> None:
    """El jitter devuelve siempre su tope, para comprobar el backoff."""
    monkeypatch.setattr(client_module._random, "uniform", lambda low, high: high)


# ---------- endpoints ----------


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        (
            lambda c: c.get_league_entries(LAN, SOLO, Tier.EMERALD, Division.II, page=3),
            "https://la1.api.riotgames.com/lol/league/v4/entries/RANKED_SOLO_5x5/EMERALD/II?page=3",
        ),
        (
            lambda c: c.get_apex_league(Platform.LAS, RankedQueue.FLEX, ApexTier.MASTER),
            "https://la2.api.riotgames.com/lol/league/v4/masterleagues/by-queue/RANKED_FLEX_SR",
        ),
        (
            lambda c: c.get_match("LA1_1"),
            "https://americas.api.riotgames.com/lol/match/v5/matches/LA1_1",
        ),
        (
            lambda c: c.get_timeline("LA2_2"),
            "https://americas.api.riotgames.com/lol/match/v5/matches/LA2_2/timeline",
        ),
        (
            lambda c: c.get_account_by_riot_id(LAN, "Nombre Año/x", "t#g"),
            "https://americas.api.riotgames.com/riot/account/v1/accounts/by-riot-id/"
            "Nombre%20A%C3%B1o%2Fx/t%23g",
        ),
    ],
)
async def test_endpoints(client, riot, call, expected) -> None:  # type: ignore[no-untyped-def]
    riot.replies = [httpx.Response(200, json={"puuid": "puuid-1"})]
    async with client:
        payload = await call(client)
    request = riot.requests[0]
    assert str(request.url) == expected
    assert request.method == "GET"
    assert request.headers["X-Riot-Token"] == CANARY_KEY
    assert CANARY_KEY not in str(request.url)
    assert payload.data == {"puuid": "puuid-1"}
    assert payload.fetched_at.tzinfo is UTC
    assert "puuid-1" not in repr(payload)


async def test_match_ids(client, riot) -> None:  # type: ignore[no-untyped-def]
    riot.replies = [httpx.Response(200, json=["LA1_1", "LA1_2"])]
    ids = await client.get_match_ids(
        LAN,
        "puuid-1",
        RankedQueue.FLEX,
        start_time=datetime(2026, 1, 1, tzinfo=UTC),
        end_time=datetime(2026, 1, 2, tzinfo=UTC),
        start=100,
        count=50,
    )
    assert ids == ["LA1_1", "LA1_2"]
    url = riot.requests[0].url
    assert url.host == "americas.api.riotgames.com"
    assert url.path == "/lol/match/v5/matches/by-puuid/puuid-1/ids"
    assert dict(url.params) == {
        "queue": "440",
        "start": "100",
        "count": "50",
        "startTime": "1767225600",
        "endTime": "1767312000",
    }


@pytest.mark.parametrize("body", [{"a": 1}, ["LA1_1", 2]])
async def test_match_ids_with_unexpected_shape(client, riot, body) -> None:  # type: ignore[no-untyped-def]
    riot.replies = [httpx.Response(200, json=body)]
    with pytest.raises(RiotUnavailableError):
        await client.get_match_ids(LAN, "puuid-1", SOLO)


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.get_match("NA1_1"),
        lambda c: c.get_match("LA1_1/timeline"),
        lambda c: c.get_match("LA1_1\n"),
        lambda c: c.get_timeline("LA1_"),
        lambda c: c.get_match_ids(LAN, "..", SOLO),
        lambda c: c.get_match_ids(LAN, "a/b", SOLO),
        lambda c: c.get_match_ids(LAN, "puuid-1", SOLO, count=0),
        lambda c: c.get_match_ids(LAN, "puuid-1", SOLO, count=101),
        lambda c: c.get_match_ids(LAN, "puuid-1", SOLO, start=-1),
        lambda c: c.get_match_ids(LAN, "puuid-1", SOLO, start_time=datetime(2026, 1, 1)),
        lambda c: c.get_league_entries(LAN, SOLO, Tier.DIAMOND, Division.I, page=0),
        lambda c: c.get_account_by_riot_id(LAN, "..", "tag"),
        lambda c: c.get_account_by_riot_id(LAN, "name", ""),
    ],
)
async def test_invalid_input_never_reaches_riot(client, riot, call) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        await call(client)
    assert riot.requests == []


def test_queue_ids() -> None:
    assert (RankedQueue.SOLO.queue_id, RankedQueue.FLEX.queue_id) == (420, 440)


# ---------- errores sin reintento ----------


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, RiotAuthError),
        (403, RiotAuthError),
        (404, RiotNotFoundError),
        (400, RiotRequestError),
        (415, RiotRequestError),
        (302, RiotRequestError),
    ],
)
async def test_fatal_status_fails_at_once(client, riot, clock, status, error) -> None:  # type: ignore[no-untyped-def]
    riot.replies = [httpx.Response(status, headers={"Location": "https://evil.example/"})]
    with pytest.raises(error) as caught:
        await client.get_match("LA1_1")
    assert caught.value.status == status
    assert caught.value.method == "match-v5.match"
    assert len(riot.requests) == 1  # ni reintento ni redirección
    assert clock.sleeps == []


# ---------- 429 ----------


async def test_429_waits_retry_after_and_retries(client, riot) -> None:  # type: ignore[no-untyped-def]
    riot.replies = [
        httpx.Response(429, headers={"Retry-After": "90"}),
        httpx.Response(200, json={"ok": True}),
    ]
    assert (await client.get_match("LA1_1")).data == {"ok": True}
    assert riot.times[1] - riot.times[0] == 90  # no se recorta al tope del backoff


@pytest.mark.parametrize(
    ("limit_type", "other_method_waits"),
    [("application", True), ("method", False), ("service", False), (None, False)],
)
async def test_429_scope(make_client, riot, clock, limit_type, other_method_waits) -> None:  # type: ignore[no-untyped-def]
    client = make_client()
    headers = {"Retry-After": "30"}
    if limit_type:
        headers["X-Rate-Limit-Type"] = limit_type
    riot.replies = [httpx.Response(429, headers=headers)] * 5 + [httpx.Response(200, json={})]
    with pytest.raises(RiotRateLimitError):
        await client.get_match("LA1_1")
    assert len(riot.requests) == 5
    before = clock.now
    await client.get_timeline("LA2_1")  # LAS comparte host, no método
    assert (clock.now - before == 30) is other_method_waits


async def test_429_without_retry_after_uses_backoff(client, riot, max_jitter) -> None:  # type: ignore[no-untyped-def]
    riot.replies = [
        httpx.Response(429),
        httpx.Response(429, headers={"Retry-After": "mañana".encode()}),
        httpx.Response(200, json={}),
    ]
    await client.get_match("LA1_1")
    assert [b - a for a, b in zip(riot.times, riot.times[1:], strict=False)] == [1, 2]


# ---------- 5xx, timeout, red y cuerpo ilegible ----------


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (httpx.Response(500), RiotServerError),
        (httpx.Response(503), RiotServerError),
        (httpx.ReadTimeout("lento"), RiotTimeoutError),
        (httpx.ConnectError("caída"), RiotUnavailableError),
        (httpx.Response(200, content=b"<html>"), RiotUnavailableError),
        (httpx.Response(200, content=b"\xff\xfe\xfd"), RiotUnavailableError),
    ],
)
async def test_temporary_failures_back_off_and_give_up(  # type: ignore[no-untyped-def]
    client, riot, clock, max_jitter, reply, error
) -> None:
    riot.replies = [reply]
    with pytest.raises(error):
        await client.get_match("LA1_1")
    assert len(riot.requests) == 5
    assert clock.sleeps == [1, 2, 4, 8]


@pytest.mark.parametrize("failure", [httpx.Response(502), httpx.ConnectTimeout("lento")])
async def test_temporary_failure_then_success(client, riot, failure) -> None:  # type: ignore[no-untyped-def]
    riot.replies = [failure, httpx.Response(200, json={"ok": True})]
    assert (await client.get_match("LA1_1")).data == {"ok": True}
    assert len(riot.requests) == 2


async def test_timeout_limits_the_whole_attempt(  # type: ignore[no-untyped-def]
    settings, clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """I-01: el timeout de httpx es por operación; una respuesta a cuentagotas lo esquiva."""
    monkeypatch.setattr(client_module, "TIMEOUT_SECONDS", 0.05)
    attempts = 0

    async def trickle():  # type: ignore[no-untyped-def]
        for _ in range(20):  # cada trozo llega a tiempo; el total son 0,4 s
            await asyncio.sleep(0.02)
            yield b" "
        yield b"{}"

    def slow(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(200, content=trickle())

    limiter = RateLimiter({1: 20}, clock=clock, sleep=clock.sleep)
    client = RiotClient(settings, limiter=limiter, transport=httpx.MockTransport(slow))
    started = time.monotonic()
    async with client:
        with pytest.raises(RiotTimeoutError) as caught:
            await client.get_match("LA1_1")
    assert attempts == 5
    assert time.monotonic() - started < 1  # sin el tope serían unos 2 s
    assert caught.value.__context__ is None


def test_backoff_has_full_jitter_and_a_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    bounds: list[tuple[float, float]] = []

    def record(low: float, high: float) -> float:
        bounds.append((low, high))
        return low

    monkeypatch.setattr(client_module._random, "uniform", record)
    for attempt in (1, 4, 12):
        client_module._backoff(attempt)
    assert bounds == [(0, 1), (0, 8), (0, 60)]


# ---------- límites ----------


async def test_lan_and_las_share_the_americas_quota(make_client, riot) -> None:  # type: ignore[no-untyped-def]
    client = make_client(app_limits={1: 1})
    await client.get_match("LA1_1")
    await client.get_match("LA2_1")
    assert riot.times[1] - riot.times[0] == 1.25


async def test_response_headers_update_the_limiter(client, riot) -> None:  # type: ignore[no-untyped-def]
    riot.replies = [httpx.Response(200, json={}, headers={"X-Method-Rate-Limit": "1:10"})]
    await client.get_match("LA1_1")
    await client.get_match("LA1_2")
    assert riot.times[1] - riot.times[0] == 10.25


async def test_default_limiter_uses_settings(riot, settings) -> None:  # type: ignore[no-untyped-def]
    async with RiotClient(settings, transport=httpx.MockTransport(riot)) as client:
        await client.get_match("LA1_1")
    assert len(riot.requests) == 1


# ---------- la key y el PUUID no se filtran ----------


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(401),
        httpx.Response(404),
        httpx.Response(400),
        httpx.Response(429, headers={"Retry-After": "1"}),
        httpx.Response(500),
        httpx.ReadTimeout("canary-puuid canary-key-no-real"),
        httpx.ConnectError("canary-puuid canary-key-no-real"),
        httpx.Response(200, content=b"canary-puuid"),
    ],
)
async def test_errors_and_logs_leak_nothing(client, riot, caplog, reply) -> None:  # type: ignore[no-untyped-def]
    caplog.set_level(logging.DEBUG)
    riot.replies = [reply]
    calls = [
        client.get_match_ids(LAN, "canary-puuid", SOLO),
        client.get_account_by_riot_id(LAN, "canary-name", "canary-tag"),
    ]
    for call in calls:
        try:
            await call
        except Exception as error:
            text = "".join(traceback.format_exception(error)) + repr(error)
            assert error.__context__ is None  # la excepción de httpx no viaja colgada
            assert error.__cause__ is None
        else:
            pytest.fail("debía fallar")
        for secret in (CANARY_KEY, "canary-puuid", "canary-name", "canary-tag", "riotgames.com"):
            assert secret not in text
            assert secret not in caplog.text


def test_http_loggers_are_quiet(client) -> None:  # type: ignore[no-untyped-def]
    for name in ("httpx", "httpcore"):
        assert logging.getLogger(name).level == logging.WARNING


async def test_key_is_stripped(riot) -> None:  # type: ignore[no-untyped-def]
    # Un salto de línea pegado al copiar la key rompería la cabecera
    settings = RiotSettings(riot_api_key=SecretStr(f" {CANARY_KEY}\n"), _env_file=None)  # type: ignore[call-arg]
    async with RiotClient(settings, transport=httpx.MockTransport(riot)) as client:
        await client.get_match("LA1_1")
    assert riot.requests[0].headers["X-Riot-Token"] == CANARY_KEY


def test_settings_errors_hide_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RIOT_API_KEY", CANARY_KEY)
    monkeypatch.setenv("REQUESTS_PER_SECOND", "canary-value")
    with pytest.raises(ValidationError) as caught:
        RiotSettings(_env_file=None)  # type: ignore[call-arg]
    assert "canary" not in str(caught.value)


@pytest.mark.parametrize(
    "key",
    ["", "   ", "canary-ke\ny", "canary key", "canary-kéy", "canary-key\u2019", "canary_key"],
)
def test_badly_copied_key_is_rejected_without_showing_it(key: str) -> None:
    with pytest.raises(ValidationError) as caught:
        RiotSettings(riot_api_key=SecretStr(key), _env_file=None)  # type: ignore[call-arg]
    text = "".join(traceback.format_exception(caught.value)) + repr(caught.value)
    assert "canary" not in text
