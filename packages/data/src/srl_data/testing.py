"""Datos inventados para probar el pipeline sin Riot.

`make_raw` escribe un `raw/` y un `static/` sintéticos con el contrato real. `make_sample` los
pasa por `build_clean`, así que la muestra cumple exactamente lo mismo que los datos de verdad.
Ninguna cifra describe el juego real.
"""

import json
import random
import shutil
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import JsonValue
from srl_schemas.patch import Patch
from srl_schemas.platform import Platform
from srl_schemas.raw import RawKind, RawRecord, dump_raw, raw_path, redact

from srl_data.build import build_clean
from srl_data.layout import MANIFEST_NAME, Stage

SAMPLE_PATCHES = (Patch(16, 22), Patch(16, 23), Patch(16, 24))
ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
CHAMPIONS_PER_ROLE = 5
COMPONENT_ITEM = 1001
COMPLETED_ITEMS = tuple(range(9001, 9009))
ITEM_COST = 3000

_FIRST_DAY = datetime(2026, 11, 1, tzinfo=UTC)
_PATCH_DAYS = 14
_GOLD = (390, 380, 400, 420, 280)
_CS = (6.5, 5.5, 7.0, 7.5, 1.2)
_XP = (560, 480, 550, 430, 380)
_DAMAGE = (600, 450, 750, 700, 300)
_LEVEL_XP = (
    *(0, 280, 660, 1140, 1720, 2400, 3180, 4060, 5040, 6120),
    *(7300, 8580, 9960, 11440, 13020, 14700, 16480, 18360),
)


@dataclass(slots=True)
class _Player:
    """Acumulados de un participante mientras se inventa la partida."""

    gold: float = 500.0
    cs: float = 0.0
    xp: float = 0.0
    damage: float = 0.0
    level: int = 1
    kills: int = 0
    deaths: int = 0
    assists: int = 0


def make_raw(data_dir: Path, *, matches: int = 20, seed: int = 0) -> None:
    """Escribe `raw/` y `static/` sintéticos: dos plataformas y tres parches."""
    if matches < 1:
        raise ValueError("matches debe ser al menos 1")
    rng = random.Random(seed)  # noqa: S311 - datos de prueba, no criptografía
    players = [f"puuid-sintetico-{n}" for n in range(max(20, matches * 3))]

    for index in range(matches):
        platform = list(Platform)[index % 2]
        patch = SAMPLE_PATCHES[(index // 2) % len(SAMPLE_PATCHES)]
        match_id = f"{platform.value.upper()}_{index + 1:010d}"
        started = _FIRST_DAY + timedelta(
            days=_PATCH_DAYS * SAMPLE_PATCHES.index(patch),
            minutes=rng.randrange(_PATCH_DAYS * 24 * 60),
        )
        match, timeline = _game(rng, match_id, platform, patch, started, players)
        fetched = started + timedelta(days=1)
        _write(data_dir, RawKind.MATCH, platform, match_id, fetched, match)
        _write(data_dir, RawKind.TIMELINE, platform, match_id, fetched, timeline)

    _leagues(data_dir, players)
    for patch in SAMPLE_PATCHES:
        _static(data_dir, patch)


def make_sample(data_dir: Path, *, matches: int = 20, seed: int = 0) -> None:
    """Crea un `clean/` sintético y válido. Misma semilla, mismos datos.

    No escribe sobre datos reales: falla si `data_dir` tiene `raw/` o un `clean/` que no salió
    de aquí.
    """
    manifest = data_dir / Stage.CLEAN.value / MANIFEST_NAME
    real_clean = (data_dir / Stage.CLEAN.value).exists() and not (
        manifest.is_file() and json.loads(manifest.read_text(encoding="utf-8")).get("synthetic")
    )
    if (data_dir / "raw").exists() or real_clean:
        raise FileExistsError(f"{data_dir} tiene datos que no son una muestra: usa otra carpeta.")

    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        make_raw(work, matches=matches, seed=seed)
        # Sal fija por semilla: la muestra es reproducible. Nunca se usa con datos reales.
        salt = work / "private" / "player_salt"
        salt.parent.mkdir(parents=True)
        salt.write_bytes(random.Random(seed).randbytes(32))  # noqa: S311
        build_clean(work)

        for folder in (Stage.CLEAN.value, "rejected"):
            if (data_dir / folder).exists():
                shutil.rmtree(data_dir / folder)
            if (work / folder).exists():
                shutil.copytree(work / folder, data_dir / folder)

    content = json.loads(manifest.read_text(encoding="utf-8"))
    content["synthetic"] = True
    manifest.write_text(json.dumps(content, indent=2), encoding="utf-8")


def _write(
    data_dir: Path,
    kind: RawKind,
    platform: Platform,
    key: str,
    fetched_at: datetime,
    payload: JsonValue,
) -> None:
    record = RawRecord[JsonValue](
        kind=kind, platform=platform, key=key, fetched_at=fetched_at, payload=redact(payload)
    )
    path = raw_path(data_dir / "raw", kind, platform, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(dump_raw(record))


def _perks(rng: random.Random) -> dict[str, Any]:
    def style(description: str, tree: int, runes: int) -> dict[str, Any]:
        picks = [{"perk": tree + 1 + rng.randrange(20)} for _ in range(runes)]
        return {"description": description, "style": tree, "selections": picks}

    primary, secondary = rng.sample((8000, 8100, 8200, 8300, 8400), 2)
    return {
        "statPerks": {"offense": 5008, "flex": 5008, "defense": 5001},
        "styles": [style("primaryStyle", primary, 4), style("subStyle", secondary, 2)],
    }


def _game(
    rng: random.Random,
    match_id: str,
    platform: Platform,
    patch: Patch,
    started: datetime,
    players: list[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Una partida completa y coherente: totales finales, frames y eventos cuadran entre sí."""
    minutes = rng.randrange(18, 40)
    duration_ms = minutes * 60_000 + rng.randrange(5_000, 55_000)
    blue_edge = rng.gauss(0, 1)
    blue_wins = rng.random() < (0.75 if blue_edge > 0 else 0.25)
    champions = [rng.sample(range(CHAMPIONS_PER_ROLE), 2) for _ in ROLES]
    puuids = rng.sample(players, 10)

    moments = [index * 60_000 + index * 12 for index in range(minutes + 1)] + [duration_ms]
    state = [_Player() for _ in range(10)]
    frames: list[dict[str, Any]] = []

    for index, moment in enumerate(moments):
        before = moments[index - 1] if index else 0
        events: list[dict[str, Any]] = []

        def inside(low: int = before, high: int = moment) -> int:
            return rng.randrange(low + 1, high)

        participant_frames: dict[str, Any] = {}
        for slot, player in enumerate(state):
            role = slot % 5
            edge = blue_edge if slot < 5 else -blue_edge
            pace = max(0.2, 1 + 0.06 * edge) * (moment - before) / 60_000
            old_items = int(player.gold) // ITEM_COST
            gains = [
                max(0.0, rng.gauss(1, 0.3)) * rate[role] * pace
                for rate in (_GOLD, _CS, _XP, _DAMAGE)
            ]
            player.gold += gains[0]
            player.cs += gains[1]
            player.xp += gains[2]
            player.damage += gains[3]
            level = sum(player.xp >= needed for needed in _LEVEL_XP)

            for reached in range(player.level + 1, level + 1):
                events.append(
                    {
                        "type": "LEVEL_UP",
                        "timestamp": inside(),
                        "participantId": slot + 1,
                        "level": reached,
                    }
                )
                events.append(
                    {
                        "type": "SKILL_LEVEL_UP",
                        "timestamp": inside(),
                        "participantId": slot + 1,
                        "skillSlot": 1 + rng.randrange(4),
                        "levelUpType": "NORMAL",
                    }
                )
            player.level = level

            items = min(int(player.gold) // ITEM_COST, 6)
            if items > min(old_items, 6):
                events.append(
                    {
                        "type": "ITEM_PURCHASED",
                        "timestamp": inside(),
                        "participantId": slot + 1,
                        "itemId": COMPLETED_ITEMS[(slot + items) % len(COMPLETED_ITEMS)],
                    }
                )

            cs = int(player.cs)
            jungle = int(cs * (0.85 if role == 1 else 0.05))
            participant_frames[str(slot + 1)] = {
                "participantId": slot + 1,
                "level": level,
                "totalGold": int(player.gold),
                "currentGold": int(player.gold) % ITEM_COST,
                "xp": int(player.xp),
                "minionsKilled": cs - jungle,
                "jungleMinionsKilled": jungle,
                "championStats": {
                    "healthMax": 600 + 100 * level,
                    "abilityPower": items * 90 if role == 2 else 0,
                    "armor": 30 + 4 * level,
                    "attackDamage": 60 + 3 * level,
                    "attackSpeed": 100 + 2 * level,
                    "magicResist": 32 + level,
                },
                "damageStats": {"totalDamageDoneToChampions": int(player.damage)},
            }

        if index:
            events.extend(_team_events(rng, index, inside, state, blue_edge))
        events.sort(key=lambda event: event["timestamp"])
        frames.append(
            {"timestamp": moment, "participantFrames": participant_frames, "events": events}
        )

    last = frames[-1]["participantFrames"]
    participants = []
    for slot, player in enumerate(state):
        role = slot % 5
        frame = last[str(slot + 1)]
        items = min(frame["totalGold"] // ITEM_COST, 6)
        champion = role * CHAMPIONS_PER_ROLE + champions[role][slot // 5] + 1
        participants.append(
            {
                "participantId": slot + 1,
                "puuid": puuids[slot],
                "teamId": 100 if slot < 5 else 200,
                "championId": champion,
                "championName": f"Sintetico{champion}",
                "win": (slot < 5) == blue_wins,
                "gameEndedInEarlySurrender": False,
                "timePlayed": duration_ms // 1000,
                "champLevel": frame["level"],
                "teamPosition": ROLES[role],
                "champExperience": frame["xp"],
                "kills": player.kills,
                "deaths": player.deaths,
                "assists": player.assists,
                "goldEarned": frame["totalGold"],
                "totalMinionsKilled": frame["minionsKilled"],
                "neutralMinionsKilled": frame["jungleMinionsKilled"],
                "totalDamageDealtToChampions": frame["damageStats"]["totalDamageDoneToChampions"],
                **{
                    f"item{n}": COMPLETED_ITEMS[(slot + n + 1) % 8] if n < items else 0
                    for n in range(7)
                },
                "perks": _perks(rng),
            }
        )

    match = {
        "metadata": {"matchId": match_id},
        "info": {
            "platformId": platform.value.upper(),
            "queueId": 420 if rng.random() < 0.8 else 440,
            "gameVersion": f"{patch}.100.1",
            "gameStartTimestamp": int(started.timestamp() * 1000),
            "gameDuration": duration_ms // 1000,
            "endOfGameResult": "GameComplete",
            "participants": participants,
        },
    }
    timeline = {
        "metadata": {"matchId": match_id},
        "info": {"frameInterval": 60_000, "frames": frames},
    }
    return match, timeline


def _team_events(
    rng: random.Random,
    minute: int,
    inside: Any,
    state: list[_Player],
    blue_edge: float,
) -> list[dict[str, Any]]:
    """Muertes, torres y monstruos de un tramo, a favor de quien va mejor."""

    def winner() -> int:
        return 100 if rng.random() < (0.65 if blue_edge > 0 else 0.35) else 200

    events: list[dict[str, Any]] = []
    for _ in range(2):
        if rng.random() < 0.6:
            first = 0 if winner() == 100 else 5
            killer, assist = rng.sample(range(first, first + 5), 2)
            victim = (5 - first) + rng.randrange(5)
            state[killer].kills += 1
            state[victim].deaths += 1
            state[assist].assists += 1
            events.append(
                {
                    "type": "CHAMPION_KILL",
                    "timestamp": inside(),
                    "killerId": killer + 1,
                    "victimId": victim + 1,
                    "assistingParticipantIds": [assist + 1],
                }
            )
    if minute >= 10 and rng.random() < 0.25:
        team = winner()
        events.append(
            {
                "type": "BUILDING_KILL",
                "timestamp": inside(),
                "teamId": 300 - team,  # Riot envía el dueño del edificio
                "killerId": (1 if team == 100 else 6) + rng.randrange(5),
                "buildingType": "TOWER_BUILDING",
                "towerType": "OUTER_TURRET",
            }
        )
    if minute >= 6 and minute % 5 == 1:
        team = winner()
        events.append(
            {
                "type": "ELITE_MONSTER_KILL",
                "timestamp": inside(),
                "killerId": (1 if team == 100 else 6) + rng.randrange(5),
                "killerTeamId": team,
                "monsterType": "DRAGON",
                "monsterSubType": "FIRE_DRAGON",
            }
        )
    events.append({"type": "WARD_PLACED", "timestamp": inside(), "creatorId": 1})
    return events


def _leagues(data_dir: Path, players: list[str]) -> None:
    """Fotos de league-v4 a mitad de cada parche. Uno de cada diez jugadores queda sin tier."""
    for number in range(len(SAMPLE_PATCHES)):
        taken = _FIRST_DAY + timedelta(days=_PATCH_DAYS * number + _PATCH_DAYS // 2)
        day = taken.date().isoformat()
        for platform in Platform:
            for queue in ("RANKED_SOLO_5x5", "RANKED_FLEX_SR"):
                for tier, first in (("EMERALD", 0), ("DIAMOND", 1)):
                    entries: list[JsonValue] = [
                        {"puuid": puuid, "queueType": queue, "tier": tier, "rank": "II"}
                        for position, puuid in enumerate(players)
                        if position % 10 in range(first, 8, 2)
                    ]
                    key = f"{day}_{queue}_{tier}_II_p0001"
                    _write(data_dir, RawKind.LEAGUE_ENTRIES, platform, key, taken, entries)
                apex: JsonValue = {
                    "tier": "MASTER",
                    "queue": queue,
                    "entries": [
                        {"puuid": puuid}
                        for position, puuid in enumerate(players)
                        if position % 10 == 8
                    ],
                }
                key = f"{day}_{queue}_MASTER"
                _write(data_dir, RawKind.LEAGUE_APEX, platform, key, taken, apex)


def _static(data_dir: Path, patch: Patch) -> None:
    """Data Dragon inventado, con la forma del real."""
    folder = data_dir / "static" / "ddragon" / str(patch.patch_id)
    folder.mkdir(parents=True, exist_ok=True)
    stats = {
        **{"hp": 600, "hpperlevel": 100, "armor": 30, "armorperlevel": 4},
        **{"spellblock": 32, "spellblockperlevel": 1.3},
        **{"attackdamage": 60, "attackdamageperlevel": 3},
        **{"attackspeed": 0.65, "attackspeedperlevel": 2},
    }
    champions = {
        f"Sintetico{n}": {
            "id": f"Sintetico{n}",
            "key": str(n),
            "name": f"Campeón sintético {n}",
            "tags": ["Synthetic"],
            "stats": stats,
        }
        for n in range(1, len(ROLES) * CHAMPIONS_PER_ROLE + 1)
    }
    items: dict[str, Any] = {
        str(COMPONENT_ITEM): {
            "name": "Componente sintético",
            "gold": {"total": 400},
            "maps": {"11": True},
            "into": [str(item) for item in COMPLETED_ITEMS],
            "stats": {"FlatHPPoolMod": 150},
        }
    }
    for item in COMPLETED_ITEMS:
        items[str(item)] = {
            "name": f"Ítem sintético {item}",
            "gold": {"total": ITEM_COST},
            "maps": {"11": True},
            "from": [str(COMPONENT_ITEM)],
            "stats": {"FlatPhysicalDamageMod": 40},
        }
    for name, content in (("champion.json", champions), ("item.json", items)):
        (folder / name).write_text(json.dumps({"data": content}), encoding="utf-8")
