"""Crawler de punta a punta con Riot simulado."""

import json
import logging
from datetime import timedelta

import httpx
import pytest
from srl_ingestion.crawler import FormatChangedError
from srl_ingestion.state import AlreadyRunningError, CrawlerState
from srl_ingestion.storage import QUARANTINE, RAW, Storage, StorageError
from srl_riot_client import RankedQueue, RiotAuthError, RiotRateLimitError
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, load_raw

pytestmark = pytest.mark.anyio

ALL = ["LA1_1", "LA1_2", "LA1_3", "LA2_1", "LA2_2"]


def _keys(data_dir, stage, kind):  # type: ignore[no-untyped-def]
    return sorted(key for k, _, key, _ in Storage(data_dir).files(stage) if k is kind)


def _status(code, **headers):  # type: ignore[no-untyped-def]
    return lambda request: httpx.Response(code, headers=headers)


def _json(body):  # type: ignore[no-untyped-def]
    return lambda request: httpx.Response(200, json=body)


async def test_downloads_every_match_and_redacts(crawl, riot, data_dir) -> None:  # type: ignore[no-untyped-def]
    report = await crawl()
    assert (report.complete_matches, report.downloaded, report.players_scanned) == (5, 5, 2)
    assert _keys(data_dir, RAW, RawKind.MATCH) == ALL
    assert _keys(data_dir, RAW, RawKind.TIMELINE) == ALL
    for _, _, _, path in Storage(data_dir).files(RAW):
        text = str(load_raw(path.read_bytes(), RawRecord[object]).payload)
        assert "canary-name" not in text
        assert "canary-summoner" not in text
    assert not list(data_dir.rglob("*.tmp"))


async def test_cut_at_any_request_never_repeats_a_download(crawl, riot, docs, data_dir) -> None:  # type: ignore[no-untyped-def]
    await crawl()
    total = len(riot.requests)
    for cut_after in range(total):
        riot.requests.clear()
        riot.answered.clear()
        for path in data_dir.rglob("*"):
            if path.is_file():
                path.unlink()
        riot.cut_after = cut_after
        with pytest.raises(docs.cut):
            await crawl()
        riot.cut_after = None
        await crawl()
        downloads = {p: n for p, n in riot.answered.items() if "/matches/LA" in p}
        assert len(downloads) == 10, cut_after  # 5 match + 5 timeline
        assert set(downloads.values()) == {1}, cut_after


async def test_missing_timeline_is_the_only_request(crawl, riot, data_dir) -> None:  # type: ignore[no-untyped-def]
    await crawl()
    Storage(data_dir).path(RAW, RawKind.TIMELINE, Platform.LAN, "LA1_2").unlink()
    (data_dir / "state" / "ingestion.sqlite").unlink()  # borrarlo no repite descargas
    riot.requests.clear()
    report = await crawl()
    assert riot.paths("/matches/LA") == ["/lol/match/v5/matches/LA1_2/timeline"]
    assert (report.downloaded, report.complete_matches) == (1, 5)


async def test_second_run_asks_only_for_new_ids(crawl, riot, docs) -> None:  # type: ignore[no-untyped-def]
    await crawl()
    first = [r for r in riot.requests if r.url.path.endswith("/ids")]
    assert first[0].url.params["startTime"] == str(int((docs.now - timedelta(days=14)).timestamp()))
    riot.requests.clear()
    await crawl(now=docs.now + timedelta(hours=5))
    second = [r for r in riot.requests if r.url.path.endswith("/ids")]
    assert {r.url.params["startTime"] for r in second} == {
        str(int((docs.now - timedelta(hours=2)).timestamp()))
    }
    assert riot.paths("/matches/LA") == []
    assert riot.paths("league") == []  # la foto del día se relee


async def test_solo_and_flex_scans_are_independent(crawl, riot, data_dir) -> None:  # type: ignore[no-untyped-def]
    riot.ladder = {"la1": riot.ladder["la1"], "la2": []}
    await crawl(queues=(RankedQueue.SOLO, RankedQueue.FLEX))
    queues = [r.url.params["queue"] for r in riot.requests if r.url.path.endswith("/ids")]
    assert sorted(queues) == ["420", "440"]
    with CrawlerState(data_dir) as state:
        for queue in RankedQueue:
            assert state.scanned_until(Platform.LAN, queue, "puuid-lan") is not None
            assert state.scanned_until(Platform.LAS, queue, "puuid-lan") is None


async def test_ids_are_paginated_and_foreign_ones_dropped(crawl, riot) -> None:  # type: ignore[no-untyped-def]
    riot.ids["puuid-lan"] = ["NA1_9", "LA1_x"] + [f"LA1_{n}" for n in range(1, 149)]
    riot.ids["puuid-las"] = []
    report = await crawl()
    starts = [r.url.params["start"] for r in riot.requests if "puuid-lan/ids" in r.url.path]
    assert starts == ["0", "100"]
    assert report.downloaded == 148
    assert riot.paths("NA1") == []


async def test_max_matches_is_a_total(crawl, riot) -> None:  # type: ignore[no-untyped-def]
    assert (await crawl(max_matches=2)).complete_matches == 2
    riot.requests.clear()
    assert (await crawl(max_matches=2)).downloaded == 0
    assert riot.requests == []
    report = await crawl(max_matches=4)
    assert (report.downloaded, report.complete_matches) == (2, 4)


async def test_short_pilot_mixes_players_and_platforms(crawl, riot, data_dir) -> None:  # type: ignore[no-untyped-def]
    riot.ids["puuid-lan"] = [f"LA1_{n}" for n in range(1, 51)]
    riot.ids["puuid-las"] = [f"LA2_{n}" for n in range(1, 51)]
    await crawl(max_matches=20)
    keys = _keys(data_dir, RAW, RawKind.MATCH)
    assert sum(k.startswith("LA1") for k in keys) == 10
    assert sum(k.startswith("LA2") for k in keys) == 10


async def test_max_pages_limits_the_ladder(crawl, riot) -> None:  # type: ignore[no-untyped-def]
    riot.overrides["/EMERALD/I"] = _json(
        [{"puuid": "puuid-x", "queueType": "q", "tier": "EMERALD", "rank": "I"}]
    )
    await crawl(max_pages=2, platforms=(Platform.LAN,))
    pages = [r.url.params["page"] for r in riot.requests if r.url.path.endswith("/EMERALD/I")]
    assert pages == ["1", "2"]


# ---------- league ----------


async def test_bad_entry_keeps_the_page_and_the_good_players(crawl, riot, docs, data_dir) -> None:  # type: ignore[no-untyped-def]
    riot.ladder["la1"] = [
        docs.entry("puuid-lan"),
        {"puuid": "puuid-malo"},
        "basura",
        docs.entry("../x"),
    ]
    report = await crawl()
    assert report.downloaded == 5
    assert report.invalid_entries == 2  # {puuid-malo} y "basura"
    assert riot.paths("puuid-malo") == []
    pages = [
        load_raw(path.read_bytes(), RawRecord[list[object]]).payload
        for kind, platform, key, path in Storage(data_dir).files(RAW)
        if kind is RawKind.LEAGUE_ENTRIES
        and platform is Platform.LAN
        and key.endswith("I_p0001")
        and "EMERALD_I_" in key
    ]
    assert len(pages[0]) == 4  # página completa (redactada)
    assert report.quarantined == 0


async def test_broken_league_document_goes_to_quarantine(crawl, riot, data_dir) -> None:  # type: ignore[no-untyped-def]
    riot.overrides["/EMERALD/I"] = _json({"status": "raro"})
    riot.overrides["/masterleagues/by-queue/RANKED_SOLO_5x5"] = _json({"entries": []})
    report = await crawl(platforms=(Platform.LAN,))
    assert report.quarantined == 2
    assert _keys(data_dir, QUARANTINE, RawKind.LEAGUE_ENTRIES)
    assert _keys(data_dir, QUARANTINE, RawKind.LEAGUE_APEX)
    riot.requests.clear()
    await crawl(platforms=(Platform.LAN,))
    assert riot.paths("masterleagues") == []  # lo que está en cuarentena no se pide
    assert riot.paths("/EMERALD/I") == []


async def test_apex_players_are_used(crawl, riot) -> None:  # type: ignore[no-untyped-def]
    riot.ladder["la1"] = []
    riot.overrides["challengerleagues/by-queue/RANKED_SOLO_5x5"] = _json(
        {"tier": "CHALLENGER", "queue": "RANKED_SOLO_5x5", "entries": [{"puuid": "puuid-lan"}, {}]}
    )
    report = await crawl(platforms=(Platform.LAN,))
    assert report.downloaded == 3
    assert report.invalid_entries == 1


async def test_failed_league_request_is_skipped(crawl, riot) -> None:  # type: ignore[no-untyped-def]
    riot.overrides["/EMERALD/I"] = _status(503)
    assert (await crawl()).players_scanned == 0


# ---------- validación y cuarentena ----------


async def test_invalid_match_is_quarantined_without_leaking(
    crawl, riot, docs, data_dir, caplog
) -> None:  # type: ignore[no-untyped-def]
    caplog.set_level(logging.DEBUG)
    bad = docs.match("LA1_1", queueId="canary-value", gameDuration=None)
    bad["info"]["participants"][0]["championId"] = "canary-value"
    riot.overrides["/matches/LA1_1"] = _json(bad)
    broken = docs.timeline("LA1_2")
    broken["info"]["frames"][0]["participantFrames"] = {"canary-puuid": {}}
    riot.overrides["/matches/LA1_2/timeline"] = _json(broken)

    report = await crawl()

    assert (report.quarantined, report.downloaded) == (2, 3)
    assert _keys(data_dir, QUARANTINE, RawKind.MATCH) == ["LA1_1"]
    assert _keys(data_dir, QUARANTINE, RawKind.TIMELINE) == ["LA1_2"]
    assert "info.participants.*.championId" in caplog.text
    assert "info.frames.*.participantFrames.*" in caplog.text
    for secret in ("canary", docs.key, "puuid-", "LA1_", "LA2_"):
        assert secret not in caplog.text
    riot.requests.clear()
    await crawl()
    assert riot.paths("/matches/LA") == []  # lo de cuarentena no se vuelve a pedir


@pytest.mark.parametrize("suffix", ["", "/timeline"])
async def test_twenty_failures_in_a_row_stop_the_crawler(crawl, riot, suffix) -> None:  # type: ignore[no-untyped-def]
    riot.ids["puuid-lan"] = [f"LA1_{n}" for n in range(1, 31)]
    for match_id in riot.ids["puuid-lan"]:
        riot.overrides[f"/matches/{match_id}{suffix}"] = _json({"nuevo": "formato"})
    with pytest.raises(FormatChangedError):
        await crawl(platforms=(Platform.LAN,))
    failed = [p for p in riot.paths("/matches/LA") if p.endswith("/timeline") == bool(suffix)]
    assert len(failed) == 20


async def test_scattered_failures_do_not_stop(crawl, riot) -> None:  # type: ignore[no-untyped-def]
    riot.ids["puuid-lan"] = [f"LA1_{n}" for n in range(1, 61)]
    for n in range(1, 61, 2):
        riot.overrides[f"/matches/LA1_{n}"] = _json({"nuevo": "formato"})
    assert (await crawl(platforms=(Platform.LAN,))).quarantined == 30


# ---------- errores de Riot ----------


async def test_auth_error_stops_at_once(crawl, riot) -> None:  # type: ignore[no-untyped-def]
    riot.overrides["/matches/LA1_3"] = _status(403)
    with pytest.raises(RiotAuthError):
        await crawl()
    assert riot.requests[-1].url.path.endswith("LA1_3")


async def test_exhausted_rate_limit_stops_and_can_resume(crawl, riot) -> None:  # type: ignore[no-untyped-def]
    riot.overrides["/matches/LA1_3"] = _status(429, **{"Retry-After": "0"})
    with pytest.raises(RiotRateLimitError):
        await crawl()
    riot.overrides.clear()
    assert (await crawl()).complete_matches == 5


@pytest.mark.parametrize("code", [404, 400])
async def test_skipped_match_is_never_asked_again(crawl, riot, docs, code) -> None:  # type: ignore[no-untyped-def]
    riot.overrides["/matches/LA1_1"] = _status(code)
    report = await crawl()
    assert (report.skipped, report.downloaded) == (1, 4)
    riot.requests.clear()
    await crawl(now=docs.now + timedelta(days=1))
    assert riot.paths("LA1_1") == []


async def test_unavailable_match_stays_pending(crawl, riot) -> None:  # type: ignore[no-untyped-def]
    riot.overrides["/matches/LA1_1"] = _status(503)
    report = await crawl()
    assert (report.unavailable, report.downloaded) == (1, 4)
    assert len(riot.paths("/matches/LA1_1")) == 5  # los 5 intentos del cliente, una sola vez
    riot.overrides.clear()
    assert (await crawl()).complete_matches == 5


@pytest.mark.parametrize(("code", "unavailable"), [(503, 1), (404, 0)])
async def test_failed_player_search_is_not_recorded(
    crawl, riot, data_dir, code, unavailable
) -> None:  # type: ignore[no-untyped-def]
    riot.overrides["puuid-lan/ids"] = _status(code)
    report = await crawl()
    assert (report.unavailable, report.players_scanned) == (unavailable, 1)
    with CrawlerState(data_dir) as state:
        assert state.scanned_until(Platform.LAN, RankedQueue.SOLO, "puuid-lan") is None


# ---------- disco y estado ----------


async def test_second_process_fails_at_start(crawl, riot, data_dir) -> None:  # type: ignore[no-untyped-def]
    with CrawlerState(data_dir), pytest.raises(AlreadyRunningError):
        await crawl()
    assert riot.requests == []


async def test_disk_error_does_not_show_the_path(crawl, data_dir, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def fail(source, target):  # type: ignore[no-untyped-def]
        raise PermissionError(13, "denegado", str(target))

    monkeypatch.setattr("srl_ingestion.storage.os.replace", fail)
    with pytest.raises(StorageError) as caught:
        await crawl()
    assert "json" not in str(caught.value)
    assert caught.value.__suppress_context__


# ---------- texto que no se puede guardar (H-21) ----------


def _raw_json(body):  # type: ignore[no-untyped-def]
    # `json.dumps` escapa el carácter suelto, como llegaría desde la red
    return lambda request: httpx.Response(200, content=json.dumps(body).encode("ascii"))


@pytest.mark.parametrize("suffix", ["", "/timeline"])
async def test_unwritable_match_is_skipped_for_good(crawl, riot, docs, caplog, suffix) -> None:  # type: ignore[no-untyped-def]
    build = docs.timeline if suffix else docs.match
    bad = build("LA1_1")
    bad["info"]["canaryField"] = "canary-\ud800"
    riot.overrides[f"/matches/LA1_1{suffix}"] = _raw_json(bad)

    report = await crawl()

    assert (report.skipped, report.downloaded) == (1, 4)
    assert "canary" not in caplog.text
    assert "LA1_" not in caplog.text
    riot.requests.clear()
    await crawl(now=docs.now + timedelta(days=1))
    assert riot.paths("LA1_1") == []


async def test_unwritable_league_page_does_not_cut_the_division(crawl, riot, docs) -> None:  # type: ignore[no-untyped-def]
    pages = {"1": [docs.entry("puuid-x", nota="\ud800")], "2": [docs.entry("puuid-lan")], "3": []}

    def ladder(request):  # type: ignore[no-untyped-def]
        return _raw_json(pages[request.url.params["page"]])(request)

    riot.overrides["/EMERALD/I"] = ladder
    report = await crawl(platforms=(Platform.LAN,))
    assert report.downloaded == 3
    assert riot.paths("puuid-x") == []


async def test_twenty_unwritable_documents_stop_the_crawler(crawl, riot, docs) -> None:  # type: ignore[no-untyped-def]
    riot.ids["puuid-lan"] = [f"LA1_{n}" for n in range(1, 31)]
    for match_id in riot.ids["puuid-lan"]:
        bad = docs.match(match_id, endOfGameResult="\ud800")
        riot.overrides[f"/matches/{match_id}"] = _raw_json(bad)
    with pytest.raises(FormatChangedError):
        await crawl(platforms=(Platform.LAN,))
    failed = [p for p in riot.paths("/matches/LA") if not p.endswith("/timeline")]
    assert len(failed) == 20
