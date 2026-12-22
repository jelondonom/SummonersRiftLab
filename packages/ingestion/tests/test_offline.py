"""`verify_raw`, `revalidate`, Data Dragon y la línea de comandos."""

import json
import logging
from datetime import UTC, datetime

import httpx
import pytest
from srl_ingestion.__main__ import main, patches_in_raw
from srl_ingestion.revalidate import revalidate
from srl_ingestion.state import AlreadyRunningError, CrawlerState
from srl_ingestion.static_data import STATIC_FILES, StaticDataError, fetch_static
from srl_ingestion.storage import QUARANTINE, RAW, Storage, build_blob, write_atomic
from srl_ingestion.verify import verify_raw
from srl_schemas import raw as raw_schema
from srl_schemas.patch import Patch
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, load_raw

FETCHED = datetime(2026, 12, 1, tzinfo=UTC)
LAN = Platform.LAN
MATCH, TIMELINE = RawKind.MATCH, RawKind.TIMELINE


def _put(data_dir, kind, key, payload, stage=RAW, platform=LAN):  # type: ignore[no-untyped-def]
    path = Storage(data_dir).path(stage, kind, platform, key)
    write_atomic(path, build_blob(kind, platform, key, payload, FETCHED))
    return path


def _pair(data_dir, docs, key, **info):  # type: ignore[no-untyped-def]
    _put(data_dir, MATCH, key, docs.match(key, **info))
    _put(data_dir, TIMELINE, key, docs.timeline(key))


# ---------- verify_raw ----------


def test_verify_clean_data(data_dir, docs) -> None:  # type: ignore[no-untyped-def]
    _pair(data_dir, docs, "LA1_1")
    _pair(data_dir, docs, "LA1_2", queueId=440, gameVersion="16.9.1")
    _put(data_dir, RawKind.LEAGUE_ENTRIES, "foto", [docs.entry("puuid-1", extra=1), {}])
    _put(data_dir, RawKind.LEAGUE_APEX, "apex", {"tier": "M", "queue": "Q", "entries": []})
    report = verify_raw(data_dir)
    assert (report.complete_matches, report.distinct_match_ids) == (2, 2)
    assert report.id_mismatches == report.unreadable_files == report.incomplete_matches == 0
    assert (report.quarantined_files, report.remakes) == (0, 0)
    assert report.invalid_league_entries == 1
    assert report.by_segment == {"LA1|420|16.24": 1, "LA1|440|16.9": 1}
    assert report.fields_never_seen == ()
    assert "match:info.participants.*.challenges.kda" in report.unmodeled_keys
    assert "match:metadata.participants" in report.unmodeled_keys
    assert "league_entries:*.extra" in report.unmodeled_keys


def test_verify_counts_every_problem(data_dir, docs) -> None:  # type: ignore[no-untyped-def]
    _pair(
        data_dir,
        docs,
        "LA1_1",
        participants=[
            {**docs.match("LA1_1")["info"]["participants"][0], "gameEndedInEarlySurrender": True}
        ],
    )
    # Misma partida con otro nombre de archivo: duplicado y descuadre
    _put(data_dir, MATCH, "LA1_9", docs.match("LA1_1", gameVersion="raro"))
    _put(data_dir, TIMELINE, "LA1_9", docs.timeline("LA1_1"))
    _put(data_dir, MATCH, "LA1_2", docs.match("LA1_2"))  # sin timeline
    broken = Storage(data_dir).path(RAW, TIMELINE, LAN, "LA1_3")
    write_atomic(broken, b"no es gzip")
    _put(data_dir, MATCH, "LA1_4", {"mal": 1})  # no cumple el modelo
    _put(data_dir, MATCH, "LA1_5", docs.match("LA1_5"), stage=QUARANTINE)
    (broken.parent / "LA1_6.json.gz.tmp").write_bytes(b"a medias")
    report = verify_raw(data_dir)
    assert report.complete_matches == 2
    assert report.distinct_match_ids == 1
    assert report.id_mismatches == 2  # match y timeline de LA1_9
    assert report.incomplete_matches == 3  # LA1_2, LA1_3, LA1_4
    assert report.unreadable_files == 2
    assert report.quarantined_files == 1
    assert report.remakes == 1
    assert report.by_segment == {"LA1|420|16.24": 1, "LA1|420|?": 1}


def test_verify_detects_missing_counters_and_hides_keys(data_dir, docs) -> None:  # type: ignore[no-untyped-def]
    match = docs.match("LA1_1")
    for participant in match["info"]["participants"]:
        del participant["goldEarned"]
        participant["mapa"] = {"canary-puuid-" + "x" * 70: {"dentro": [{"nombre": "canary"}]}}
        participant["canary raro"] = 1
    _put(data_dir, MATCH, "LA1_1", match)
    report = verify_raw(data_dir)
    assert report.fields_never_seen == ("match:info.participants.*.goldEarned",)
    assert "match:info.participants.*.mapa.*.dentro.*.nombre" in report.unmodeled_keys
    assert "canary" not in json.dumps(report.unmodeled_keys)


def test_verify_counts_bad_league_entries_apart(data_dir, docs) -> None:  # type: ignore[no-untyped-def]
    """R-01: una página sin ninguna entrada válida se lee bien; lo malo son sus entradas."""
    _put(data_dir, RawKind.LEAGUE_ENTRIES, "mala", [{}, "basura"])
    _put(data_dir, RawKind.LEAGUE_ENTRIES, "mixta", [docs.entry("puuid-1"), {}])
    _put(data_dir, RawKind.LEAGUE_APEX, "apex", {"tier": "M", "queue": "Q", "entries": [{}]})
    report = verify_raw(data_dir)
    assert (report.unreadable_files, report.invalid_league_entries) == (0, 4)
    # Un documento que no es una página sí es ilegible
    _put(data_dir, RawKind.LEAGUE_ENTRIES, "rota", {"status": "raro"})
    assert verify_raw(data_dir).unreadable_files == 1


def test_verify_report_takes_the_platform_from_the_folder(data_dir, docs) -> None:  # type: ignore[no-untyped-def]
    """H-18: `platformId` es texto libre de Riot y no llega al informe."""
    _pair(data_dir, docs, "LA1_1", platformId="canary-name")
    report = verify_raw(data_dir)
    assert report.by_segment == {"LA1|420|16.24": 1}
    assert report.id_mismatches == 1
    assert "canary" not in json.dumps(dict(report.by_segment))


# ---------- revalidate ----------


def test_revalidate_recovers_what_is_now_valid(data_dir, docs, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    # La lista de claves creció después de guardar en cuarentena
    old = _put(data_dir, MATCH, "LA1_1", docs.match("LA1_1"), stage=QUARANTINE)
    monkeypatch.setattr(raw_schema, "REDACTED_KEYS", raw_schema.REDACTED_KEYS | {"challenges"})
    bad = _put(data_dir, MATCH, "LA1_2", {"info": {"queueId": "canary"}}, stage=QUARANTINE)
    broken = Storage(data_dir).path(QUARANTINE, TIMELINE, LAN, "LA1_3")
    write_atomic(broken, b"no es gzip")
    other = Storage(data_dir).path(QUARANTINE, TIMELINE, LAN, "LA1_4")
    write_atomic(other, build_blob(TIMELINE, LAN, "LA1_5", {}, FETCHED))
    # Ya está en raw/: solo sobra la copia
    kept = _put(data_dir, MATCH, "LA1_6", docs.match("LA1_6"))
    original = kept.read_bytes()
    copy = _put(data_dir, MATCH, "LA1_6", {"mal": 1}, stage=QUARANTINE)

    report = revalidate(data_dir)

    assert (report.recovered, report.still_invalid, report.unreadable) == (2, 1, 2)
    assert report.errors == {"missing metadata": 1, "int_parsing info.queueId": 1} | {
        k: v for k, v in report.errors.items() if k.startswith("missing info.")
    }
    assert "canary" not in json.dumps(dict(report.errors))
    assert not old.exists() and not copy.exists()
    assert bad.exists() and broken.exists() and other.exists()
    assert kept.read_bytes() == original
    target = Storage(data_dir).path(RAW, MATCH, LAN, "LA1_1")
    record = load_raw(target.read_bytes(), RawRecord[object])
    assert record.fetched_at == FETCHED
    assert "challenges" not in str(record.payload)


def test_revalidate_cannot_run_with_the_crawler(data_dir) -> None:  # type: ignore[no-untyped-def]
    with CrawlerState(data_dir), pytest.raises(AlreadyRunningError):
        revalidate(data_dir)


# ---------- Data Dragon ----------


class DataDragon:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.fail: httpx.Response | Exception | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.fail, Exception):
            raise self.fail
        if self.fail is not None:
            return self.fail
        if request.url.path == "/api/versions.json":
            versions = ["16.24.2", "16.24.10", "16.23.1", "lolpatch_3.7", "../x", 5]
            return httpx.Response(200, json=versions)
        return httpx.Response(200, content=b'{"data": "tal cual"}')


@pytest.mark.anyio
async def test_static_data(data_dir, caplog) -> None:  # type: ignore[no-untyped-def]
    server = DataDragon()
    transport = httpx.MockTransport(server)
    patches = [Patch(16, 24), Patch(16, 25), Patch(16, 24)]
    saved = await fetch_static(data_dir, patches, transport=transport)
    folder = data_dir / "static" / "ddragon" / "1624"
    assert saved == [folder / name for name in STATIC_FILES]
    assert saved[0].read_bytes() == b'{"data": "tal cual"}'
    assert server.requests[1].url.path == "/cdn/16.24.10/data/es_MX/champion.json"
    assert all(r.url.host == "ddragon.leagueoflegends.com" for r in server.requests)
    assert all("X-Riot-Token" not in r.headers for r in server.requests)
    assert "16.25" in caplog.text
    server.requests.clear()
    assert await fetch_static(data_dir, [Patch(16, 24)], transport=transport) == []
    assert server.requests == []
    saved[1].unlink()
    assert await fetch_static(data_dir, [Patch(16, 24)], transport=transport) == [saved[1]]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(503),
        httpx.Response(302, headers={"Location": "https://evil.example/"}),
        httpx.Response(200, content=b"<html>"),
        httpx.Response(200, json={"no": "lista"}),
        httpx.ConnectError("caída"),
    ],
)
async def test_static_data_failures(data_dir, failure) -> None:  # type: ignore[no-untyped-def]
    server = DataDragon()
    server.fail = failure
    with pytest.raises(StaticDataError):
        await fetch_static(data_dir, [Patch(16, 24)], transport=httpx.MockTransport(server))
    assert not list(data_dir.rglob("*.json"))


# ---------- línea de comandos ----------


@pytest.fixture
def cli(tmp_path, data_dir, riot, docs, monkeypatch):  # type: ignore[no-untyped-def]
    """`main` en una carpeta vacía (sin `.env`) y con una key inventada."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RIOT_API_KEY", docs.key)
    monkeypatch.setenv("SRL_DATA_DIR", str(data_dir))

    def run(*args: str, transport=None) -> int:  # type: ignore[no-untyped-def]
        return main(list(args), transport=transport or httpx.MockTransport(riot))

    return run


def test_cli_crawl_verify_static_revalidate(cli, riot, data_dir, capsys) -> None:  # type: ignore[no-untyped-def]
    args = [
        "crawl",
        "--max-matches",
        "1",
        "--max-pages",
        "1",
        "--since",
        "2026-12-01",
        "--platform",
        "la1",
        "--queue",
        "solo",
    ]
    assert cli(*args) == 0
    assert cli("verify") == 0
    assert json.loads(capsys.readouterr().out)["complete_matches"] == 1
    assert patches_in_raw(data_dir) == {Patch(16, 24)}
    server = DataDragon()
    assert cli("static", transport=httpx.MockTransport(server)) == 0
    assert len(server.requests) == 4
    assert cli("revalidate") == 0
    assert json.loads(capsys.readouterr().out)["recovered"] == 0


@pytest.mark.parametrize(("status", "word"), [(401, "key"), (429, "tarde")])
def test_cli_stops_with_a_clear_message(cli, riot, docs, caplog, status, word) -> None:  # type: ignore[no-untyped-def]
    caplog.set_level(logging.INFO)
    riot.overrides["/ids"] = lambda r: httpx.Response(status, headers={"Retry-After": "0"})
    assert cli("crawl", "--max-pages", "1") == 2
    assert word in caplog.text
    assert docs.key not in caplog.text
    assert "puuid" not in caplog.text


def test_cli_without_key(cli, riot, monkeypatch, caplog) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("RIOT_API_KEY", "canary mal copiada")
    assert cli("crawl") == 2
    assert "canary" not in caplog.text
    assert riot.requests == []


def test_cli_reports_a_busy_folder_and_ctrl_c(cli, data_dir, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    with CrawlerState(data_dir):
        assert cli("revalidate") == 2

    def interrupt(path):  # type: ignore[no-untyped-def]
        raise KeyboardInterrupt

    monkeypatch.setattr("srl_ingestion.__main__.verify_raw", interrupt)
    assert cli("verify") == 130


@pytest.mark.parametrize(
    "args",
    [["crawl", "--max-matches", "0"], ["crawl", "--platform", "na1"], ["static", "--patch", "x"]],
)
def test_cli_rejects_bad_arguments(cli, args) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(SystemExit):
        cli(*args)
