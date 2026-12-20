"""El crawler real produce y `srl_data` real consume (CT-18 a CT-23). Sin red, key ni datos reales.

A diferencia de `test_raw_pipeline.py`, aquí nadie imita a las dos puntas: entre ellas solo hay
una carpeta.
"""

import asyncio
import os
import shutil
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
import pytest
from pydantic import SecretStr
from srl_data.build import build_clean
from srl_data.store import connect
from srl_ingestion.__main__ import patches_in_raw
from srl_ingestion.crawler import CrawlConfig, Crawler, CrawlReport
from srl_ingestion.state import CrawlerState
from srl_ingestion.static_data import fetch_static
from srl_ingestion.verify import verify_raw
from srl_riot_client import RankedQueue, RateLimiter, RiotClient, RiotSettings
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, load_raw

pytestmark = pytest.mark.anyio

# Las fotos de league llevan la hora real del cliente: las partidas tienen que ser recientes
NOW = datetime.now(UTC)
PLAYED_MS = int((NOW - timedelta(days=1)).timestamp() * 1000)
NAME_CANARY = "Nombre-Canario"
TIER_BY_QUEUE = {"RANKED_SOLO_5x5": "EMERALD", "RANKED_FLEX_SR": "DIAMOND"}
# (plataforma, queueId) -> partidas que devuelve match-v5
MATCH_IDS = {
    ("LA1", 420): ["LA1_1", "LA1_2"],
    ("LA1", 440): ["LA1_3"],
    ("LA2", 420): ["LA2_1"],
}
ALL_IDS = sorted(match_id for ids in MATCH_IDS.values() for match_id in ids)


class Cut(BaseException):
    """El proceso muere (apagón, Ctrl+C): no lo captura ningún `except Exception`."""


class FakeRiot:
    """league-v4 y match-v5 en memoria, con los payloads del contrato (`conftest.py`)."""

    def __init__(self, payload: Callable[[RawKind], Any]) -> None:
        self.payload = payload
        self.overrides: dict[str, httpx.Response] = {}  # final de la ruta -> respuesta
        self.answered: Counter[str] = Counter()  # ruta -> respuestas 200
        self.league: Callable[[str], list[Any]] = lambda queue: [
            {"puuid": "puuid-1", "queueType": queue, "tier": TIER_BY_QUEUE[queue], "rank": "I"}
        ]

    def match(self, match_id: str) -> dict[str, Any]:
        doc: dict[str, Any] = self.payload(RawKind.MATCH)
        doc["metadata"]["matchId"] = match_id
        queue_id = next(queue for (_, queue), ids in MATCH_IDS.items() if match_id in ids)
        doc["info"] |= {
            "platformId": match_id[:3],
            "queueId": queue_id,
            "gameStartTimestamp": PLAYED_MS,
        }
        for participant in doc["info"]["participants"]:
            participant["gameEndedInEarlySurrender"] = False  # si no, `data` lo ve como remake
            participant["riotIdGameName"] = NAME_CANARY
        return doc

    def timeline(self, match_id: str) -> dict[str, Any]:
        doc: dict[str, Any] = self.payload(RawKind.TIMELINE)
        doc["metadata"]["matchId"] = match_id
        return doc

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        response = next(
            (answer for end, answer in self.overrides.items() if path.endswith(end)), None
        ) or self._default(request)
        if response.status_code == 200:
            self.answered[path] += 1
        return response

    def _default(self, request: httpx.Request) -> httpx.Response:
        parts = request.url.path.split("/")
        if "by-queue" in parts:
            tier = parts[-3].removesuffix("leagues").upper()
            return httpx.Response(200, json={"tier": tier, "queue": parts[-1], "entries": []})
        if "entries" in parts:  # .../entries/<cola>/<tier>/<division>
            first = parts[-2:] == ["EMERALD", "I"] and request.url.params["page"] == "1"
            return httpx.Response(200, json=self.league(parts[-3]) if first else [])
        if parts[-1] == "ids":  # ruta regional: no dice de qué plataforma es el jugador
            wanted = int(request.url.params["queue"])
            found = [i for (_, queue), ids in MATCH_IDS.items() if queue == wanted for i in ids]
            return httpx.Response(200, json=found)
        if parts[-1] == "timeline":
            return httpx.Response(200, json=self.timeline(parts[-2]))
        return httpx.Response(200, json=self.match(parts[-1]))


def _data_dragon(request: httpx.Request) -> httpx.Response:
    """Data Dragon con la forma del real y lo mínimo dentro."""
    name = request.url.path.split("/")[-1]
    if name == "versions.json":
        return httpx.Response(200, json=["16.24.1", "16.23.1"])
    stats = dict.fromkeys(
        ("hp", "hpperlevel", "armor", "armorperlevel", "spellblock", "spellblockperlevel"), 1
    ) | dict.fromkeys(
        ("attackdamage", "attackdamageperlevel", "attackspeed", "attackspeedperlevel"), 1
    )
    content: dict[str, Any] = {
        "champion.json": {
            "data": {
                f"C{n}": {
                    "id": f"C{n}",
                    "key": str(n),
                    "name": "x",
                    "tags": ["Mage"],
                    "stats": stats,
                }
                for n in range(11, 21)
            }
        },
        "item.json": {"data": {"1055": {"name": "x", "gold": {"total": 450}}}},
        "runesReforged.json": {},
    }
    return httpx.Response(200, json=content[name])


async def _no_wait(_: float) -> None:
    await asyncio.sleep(0)


Crawl = Callable[[], Awaitable[CrawlReport]]


@pytest.fixture
def riot(payload: Callable[[RawKind], Any]) -> FakeRiot:
    return FakeRiot(payload)


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def crawl(riot: FakeRiot, data_dir: Path) -> Crawl:
    """`crawl` y después `static`, como los lanza la línea de comandos."""

    async def run() -> CrawlReport:
        settings = RiotSettings(riot_api_key=SecretStr("canary-key-no-real"), _env_file=None)  # type: ignore[call-arg]
        limiter = RateLimiter({1: 10**6}, margin=0, sleep=_no_wait)
        transport = httpx.MockTransport(riot)
        async with RiotClient(settings, limiter=limiter, transport=transport) as client:
            config = CrawlConfig(queues=(RankedQueue.SOLO, RankedQueue.FLEX))
            report = await Crawler(client, data_dir, config, now=lambda: NOW).run()
        await fetch_static(
            data_dir, patches_in_raw(data_dir), transport=httpx.MockTransport(_data_dragon)
        )
        return report

    return run


def _query(data_dir: Path, sql: str) -> list[tuple[Any, ...]]:
    con = connect(data_dir)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def _clean_ids(data_dir: Path) -> list[str]:
    return [row[0] for row in _query(data_dir, "SELECT match_id FROM clean.matches ORDER BY ALL")]


def _raw(data_dir: Path, kind: str, match_id: str, stage: str = "raw") -> Path:
    return data_dir / stage / kind / match_id[:3].lower() / f"{match_id}.json.gz"


async def test_data_reads_what_the_crawler_wrote_in_the_same_folder(  # CT-18
    crawl: Crawl, data_dir: Path
) -> None:
    downloaded = await crawl()

    report = build_clean(data_dir)

    assert downloaded.complete_matches == report.matches_read == report.matches_kept == 4
    assert report.discarded == report.invalid == {}
    assert _clean_ids(data_dir) == ALL_IDS
    assert report.rows["participants"] == report.rows["frames"] == 40
    assert (report.rows["champions"], report.rows["items"]) == (10, 1)
    # Los valores que mandó Riot llegan a las columnas
    assert _query(
        data_dir,
        "SELECT champion_id, role, kills, deaths, assists, champ_level, champ_experience, "
        "gold_earned, damage_to_champions, minions_killed, jungle_minions_killed, item1, item6, "
        "primary_style, sub_style, perk_ids, stat_flex FROM clean.participants "
        "WHERE match_id = 'LA1_1' AND participant_id = 1",
    ) == [
        (
            *(11, "MIDDLE", 3, 2, 7),  # campeón, rol, KDA
            *(16, 15001, 12001, 21001, 181, 12),  # nivel, xp, oro, daño, minions
            *(3031, 3340, 8000, 8100, [8005, 8139], 5009),  # ítems y runas
        )
    ]
    assert _query(
        data_dir,
        "SELECT total_gold, current_gold, xp, level, cs, damage_to_champions, health_max, "
        "magic_resist FROM clean.frames WHERE match_id = 'LA1_1' AND participant_id = 1",
    ) == [(701, 201, 401, 2, 12, 121, 701, 32)]
    assert _query(
        data_dir,
        "SELECT item_id, killer_id, victim_id, assist_ids, team_id, tower_type "
        "FROM clean.events WHERE match_id = 'LA1_1'",
    ) == [(1055, 3, 8, [4, 5], 200, "OUTER_TURRET")]
    for path in (data_dir / "raw").rglob("*.json.gz"):  # el nombre no llega ni al crudo
        assert NAME_CANARY not in str(load_raw(path.read_bytes(), RawRecord[Any]).payload)
    for path in (data_dir / "clean").rglob("*.parquet"):
        text = pd.read_parquet(path).to_json(default_handler=str, date_format="iso")
        assert NAME_CANARY not in text
        assert "puuid-" not in text


async def test_data_ignores_tmp_quarantine_and_half_matches(  # CT-19
    crawl: Crawl, riot: FakeRiot, data_dir: Path
) -> None:
    riot.overrides["/matches/LA1_2"] = httpx.Response(200, json={"formato": "nuevo"})
    riot.overrides["/matches/LA1_3/timeline"] = httpx.Response(404)
    await crawl()
    half = _raw(data_dir, "match", "LA1_9")  # como lo deja una escritura cortada
    shutil.copy(_raw(data_dir, "match", "LA1_1"), half.with_name(f"{half.name}.tmp"))
    assert _raw(data_dir, "match", "LA1_2", "quarantine").exists()

    report = build_clean(data_dir)

    assert _clean_ids(data_dir) == ["LA1_1", "LA2_1"]
    assert report.matches_read == 4  # el `.tmp` no cuenta
    assert report.discarded == {"falta_match_o_timeline": 2}
    assert report.invalid == {}


async def test_folder_key_and_platform_agree_everywhere(
    crawl: Crawl, data_dir: Path
) -> None:  # CT-20
    await crawl()
    build_clean(data_dir)

    documents = [*(data_dir / "raw" / "match").rglob("*.json.gz")]
    documents += (data_dir / "raw" / "timeline").rglob("*.json.gz")
    assert len(documents) == 8
    for path in documents:
        record = load_raw(path.read_bytes(), RawRecord[Any])
        key = path.name.removesuffix(".json.gz")
        assert record.platform.value == path.parent.name == key[:3].lower()
        assert record.key == record.payload["metadata"]["matchId"] == key
    assert _query(
        data_dir,
        "SELECT count(*) FROM clean.matches WHERE platform <> lower(left(match_id, 3))",
    ) == [(0,)]


@pytest.mark.parametrize(("kind", "nth"), [("match", 1), ("timeline", 1), ("timeline", 4)])
async def test_cut_while_writing_leaves_nothing_broken(  # CT-21
    crawl: Crawl,
    riot: FakeRiot,
    data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    nth: int,
) -> None:
    replace = os.replace
    writes = 0

    def dies(source: Path, target: Path) -> None:
        nonlocal writes
        if Path(target).parent.parent.name == kind:
            writes += 1
            if writes == nth:
                raise Cut
        replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr("srl_ingestion.storage.os.replace", dies)
        with pytest.raises(Cut):
            await crawl()
    assert list(data_dir.rglob("*.tmp"))  # el corte cayó a mitad de una escritura

    await crawl()

    downloads = {path: n for path, n in riot.answered.items() if "/matches/LA" in path}
    assert len(downloads) == 8  # 4 match + 4 timeline
    # Solo se repite el documento que no llegó a escribirse
    assert sorted(downloads.values()) == [1] * 7 + [2]
    assert verify_raw(data_dir).distinct_match_ids == 4
    assert build_clean(data_dir).matches_kept == 4


async def test_each_queue_has_its_own_scan_and_tier(crawl: Crawl, data_dir: Path) -> None:  # CT-22
    await crawl()
    build_clean(data_dir)

    with CrawlerState(data_dir) as state:
        for queue in RankedQueue:
            assert state.scanned_until(Platform.LAN, queue, "puuid-1") is not None
    assert _query(
        data_dir,
        "SELECT DISTINCT m.queue_id, p.tier FROM clean.participants p "
        "JOIN clean.matches m USING (match_id) WHERE p.participant_id = 1 ORDER BY ALL",
    ) == [(420, "EMERALD"), (440, "DIAMOND")]
    # Quien no está en ninguna foto queda sin tier
    assert _query(
        data_dir, "SELECT DISTINCT tier FROM clean.participants WHERE participant_id > 1"
    ) == [(None,)]


async def test_a_bad_league_entry_does_not_cost_the_others(  # CT-22
    crawl: Crawl, riot: FakeRiot, data_dir: Path
) -> None:
    good = riot.league
    riot.league = lambda queue: [{"puuid": "puuid-2"}, "basura", *good(queue)]

    report = await crawl()
    build_clean(data_dir)

    assert (report.invalid_entries, report.quarantined) == (8, 0)  # 2 x 2 colas x 2 plataformas
    assert verify_raw(data_dir).unreadable_files == 0
    assert _query(
        data_dir,
        "SELECT participant_id FROM clean.participants WHERE match_id = 'LA1_1' "
        "AND tier IS NOT NULL",
    ) == [(1,)]


async def test_verify_and_build_clean_agree_on_the_problems(  # CT-23
    crawl: Crawl, data_dir: Path
) -> None:
    await crawl()
    for kind in ("match", "timeline"):  # copia de LA1_1 con otro nombre
        shutil.copy(_raw(data_dir, kind, "LA1_1"), _raw(data_dir, kind, "LA1_9"))
    _raw(data_dir, "match", "LA1_4").write_bytes(b"no es gzip")
    shutil.copy(_raw(data_dir, "match", "LA1_1"), _raw(data_dir, "match", "LA1_5"))
    quarantined = _raw(data_dir, "match", "LA1_6", "quarantine")
    quarantined.parent.mkdir(parents=True)
    quarantined.write_bytes(b"da igual: solo se cuenta")

    found = verify_raw(data_dir)
    report = build_clean(data_dir, max_invalid_ratio=1.0)

    assert (found.complete_matches, found.distinct_match_ids) == (5, 4)
    # Descuadran LA1_9 (match y timeline) y LA1_5; ilegible, LA1_4
    assert (found.id_mismatches, found.unreadable_files) == (3, 1)
    assert (found.incomplete_matches, found.quarantined_files) == (2, 1)
    assert report.matches_kept == found.distinct_match_ids
    assert report.invalid == {"identificadores_incoherentes": 1}
    assert report.discarded == {"falta_match_o_timeline": 2}
    assert _clean_ids(data_dir) == ALL_IDS
