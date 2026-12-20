"""Piezas comunes de los tests de contrato ingestion -> data (tests/PLAN.md).

`srl_ingestion` y `srl_data` no se importan: se hablan por archivos en `raw/`. Aquí `deliver`
hace de productor y `consume` de consumidor, con las funciones de `srl_schemas.raw`.

Los payloads van en camelCase, como los manda Riot, y están escritos a mano: son la otra
mitad del contrato, independiente de los modelos. Ningún dato es de un jugador real.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, JsonValue
from srl_schemas.league import ApexLeague, LeagueEntry
from srl_schemas.match import Match
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, dump_raw, load_raw, raw_path, redact
from srl_schemas.timeline import Timeline

FETCHED_AT = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)

# Con qué modelo lee `data` cada tipo de documento
MODELS: dict[RawKind, type[BaseModel]] = {
    RawKind.MATCH: RawRecord[Match],
    RawKind.TIMELINE: RawRecord[Timeline],
    RawKind.LEAGUE_ENTRIES: RawRecord[list[LeagueEntry]],
    RawKind.LEAGUE_APEX: RawRecord[ApexLeague],
}


def _participant(number: int) -> dict[str, Any]:
    """Jugador de match-v5 con todos los campos que modelamos, ninguno en su valor por defecto."""
    return {
        "participantId": number,
        "puuid": f"puuid-{number}",
        "teamId": 100 if number <= 5 else 200,
        "championId": 10 + number,
        "championName": f"Campeon{number}",
        "win": number <= 5,
        "gameEndedInEarlySurrender": True,
        "timePlayed": 1801,
        "champLevel": 16,
        "teamPosition": "MIDDLE",
        "champExperience": 15001,
        "kills": 3,
        "deaths": 2,
        "assists": 7,
        "goldEarned": 12001,
        "totalMinionsKilled": 181,
        "neutralMinionsKilled": 12,
        "totalDamageDealtToChampions": 21001,
        "item0": 1055,
        "item1": 3031,
        "item2": 3006,
        "item3": 3072,
        "item4": 3036,
        "item5": 3139,
        "item6": 3340,
        "perks": {
            "statPerks": {"offense": 5008, "flex": 5009, "defense": 5001},
            "styles": [
                {"description": "primaryStyle", "style": 8000, "selections": [{"perk": 8005}]},
                {"description": "subStyle", "style": 8100, "selections": [{"perk": 8139}]},
            ],
        },
    }


def _participant_frame(number: int) -> dict[str, Any]:
    return {
        "participantId": number,
        "level": 2,
        "totalGold": 701,
        "currentGold": 201,
        "xp": 401,
        "minionsKilled": 8,
        "jungleMinionsKilled": 4,
        "championStats": {
            "healthMax": 701,
            "abilityPower": 9,
            "armor": 35,
            "attackDamage": 68,
            "attackSpeed": 108,
            "magicResist": 32,
        },
        "damageStats": {"totalDamageDoneToChampions": 121},
    }


def _event() -> dict[str, Any]:
    """Un evento imposible en el juego real: lleva a la vez todos los campos que modelamos."""
    return {
        "type": "CHAMPION_KILL",
        "timestamp": 59000,
        "participantId": 1,
        "itemId": 1055,
        "beforeId": 1036,
        "afterId": 1037,
        "level": 6,
        "skillSlot": 2,
        "levelUpType": "NORMAL",
        "killerId": 3,
        "victimId": 8,
        "assistingParticipantIds": [4, 5],
        "teamId": 200,
        "killerTeamId": 100,
        "monsterType": "DRAGON",
        "monsterSubType": "FIRE_DRAGON",
        "buildingType": "TOWER_BUILDING",
        "towerType": "OUTER_TURRET",
    }


def _payload(kind: RawKind) -> Any:
    """Payload nuevo en cada llamada, para que un test pueda modificarlo."""
    frame = {str(n): _participant_frame(n) for n in range(1, 11)}
    payloads: dict[RawKind, Any] = {
        RawKind.MATCH: {
            "metadata": {"matchId": "LA1_1"},
            "info": {
                "platformId": "LA1",
                "queueId": 420,
                "gameVersion": "16.24.712.1234",
                "gameStartTimestamp": 1_797_000_000_000,
                "gameDuration": 1801,
                "endOfGameResult": "GameComplete",
                "participants": [_participant(n) for n in range(1, 11)],
            },
        },
        RawKind.TIMELINE: {
            "metadata": {"matchId": "LA1_1"},
            "info": {
                "frameInterval": 60000,
                "frames": [{"timestamp": 60021, "participantFrames": frame, "events": [_event()]}],
            },
        },
        RawKind.LEAGUE_ENTRIES: [
            {"puuid": "puuid-1", "queueType": "RANKED_SOLO_5x5", "tier": "EMERALD", "rank": "II"},
            {"puuid": "puuid-2", "queueType": "RANKED_FLEX_SR", "tier": "DIAMOND", "rank": "IV"},
        ],
        RawKind.LEAGUE_APEX: {
            "tier": "MASTER",
            "queue": "RANKED_SOLO_5x5",
            "entries": [{"puuid": "puuid-1"}],
        },
    }
    return payloads[kind]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def models() -> dict[RawKind, type[BaseModel]]:
    return MODELS


@pytest.fixture
def payload() -> Callable[[RawKind], Any]:
    return _payload


@pytest.fixture
def deliver(tmp_path: Path) -> Callable[..., Path]:
    """Productor: redacta, envuelve y escribe en `<tmp>/raw/`, como hará la ingesta."""

    def write(
        kind: RawKind,
        body: JsonValue,
        *,
        platform: Platform = Platform.LAN,
        key: str = "LA1_1",
        fetched_at: datetime = FETCHED_AT,
    ) -> Path:
        record = RawRecord[JsonValue](
            kind=kind, platform=platform, key=key, fetched_at=fetched_at, payload=redact(body)
        )
        path = raw_path(tmp_path / "raw", kind, platform, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(dump_raw(record))
        return path

    return write


@pytest.fixture
def consume() -> Callable[[RawKind, Path], Any]:
    """Consumidor: lee los bytes y valida con el modelo del tipo, como hará `srl_data`."""

    def read(kind: RawKind, path: Path) -> Any:
        return load_raw(path.read_bytes(), MODELS[kind])

    return read
