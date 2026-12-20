"""Lo que `ingestion` escribe, `data` lo lee sin perder nada (CT-01 a CT-07, CT-12 a CT-14)."""

import gzip
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, JsonValue, ValidationError
from srl_schemas.patch import Patch
from srl_schemas.raw import RawKind, RawRecord, load_raw

CANARY = "puuid-canario"


def _assert_came_through(sent: Any, read: Any, where: str = "payload") -> None:
    """Cada valor enviado por Riot sigue en el modelo leído, con el mismo nombre.

    Se recorre lo enviado y no lo leído: un campo nuevo en el modelo no rompe el contrato,
    pero un alias mal escrito o un campo eliminado sí.
    """
    if isinstance(sent, dict):
        for key, value in sent.items():
            assert key in read, f"{where}.{key}: se envía y el modelo no lo lee"
            _assert_came_through(value, read[key], f"{where}.{key}")
    elif isinstance(sent, list):
        assert len(read) == len(sent), where
        for index, (one, other) in enumerate(zip(sent, read, strict=True)):
            _assert_came_through(one, other, f"{where}[{index}]")
    else:
        assert read == sent, where


def _at(body: Any, path: tuple[str | int, ...]) -> Any:
    for step in path:
        body = body[step]
    return body


# ---------- ida y vuelta ----------


@pytest.mark.parametrize("kind", list(RawKind))
def test_every_sent_value_reaches_the_consumer(  # CT-01, CT-02, CT-03, CT-04
    kind: RawKind,
    models: dict[RawKind, type[BaseModel]],
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
) -> None:
    assert set(models) == set(RawKind)  # un RawKind nuevo necesita modelo y payload
    sent = payload(kind)

    record = consume(kind, deliver(kind, sent))

    assert record.kind is kind
    read = record.model_dump(mode="json", by_alias=True)["payload"]
    _assert_came_through(sent, read)


def test_consumer_sees_typed_snake_case_fields(  # CT-01, CT-02
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
) -> None:
    match = consume(RawKind.MATCH, deliver(RawKind.MATCH, payload(RawKind.MATCH))).payload
    kind = RawKind.TIMELINE
    timeline = consume(kind, deliver(kind, payload(kind))).payload

    assert match.info.participants[0].gold_earned == 12001
    assert list(timeline.info.frames[0].participant_frames) == list(range(1, 11))  # int, no str
    # match y timeline de una partida se unen por matchId y participantId
    assert timeline.metadata.match_id == match.metadata.match_id
    assert {p.participant_id for p in match.info.participants} == set(
        timeline.info.frames[0].participant_frames
    )


def test_empty_league_page_reaches_the_consumer(  # CT-03
    deliver: Callable[..., Path], consume: Callable[[RawKind, Path], Any]
) -> None:
    kind = RawKind.LEAGUE_ENTRIES

    assert consume(kind, deliver(kind, [])).payload == []


# ---------- cambios de Riot ----------


def test_new_riot_fields_are_ignored_but_kept_on_disk(  # CT-05
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
) -> None:
    match, timeline = payload(RawKind.MATCH), payload(RawKind.TIMELINE)
    match["info"]["participants"][0]["challenges"] = {"kda": 5}
    timeline["info"]["frames"][0]["events"].append({"type": "EVENTO_NUEVO", "timestamp": 1, "x": 2})

    match_path = deliver(RawKind.MATCH, match)
    timeline_path = deliver(RawKind.TIMELINE, timeline)

    player = consume(RawKind.MATCH, match_path).payload.info.participants[0]
    events = consume(RawKind.TIMELINE, timeline_path).payload.info.frames[0].events
    assert not hasattr(player, "challenges")
    assert events[-1].type == "EVENTO_NUEVO"
    stored = load_raw(match_path.read_bytes(), RawRecord[JsonValue]).payload
    assert stored == match  # el crudo conserva lo que aún no modelamos


def test_omitted_counters_are_zero(  # CT-06
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
) -> None:
    match, timeline = payload(RawKind.MATCH), payload(RawKind.TIMELINE)
    counters = ["kills", "deaths", "assists", "goldEarned", "champExperience"]
    counters += ["totalMinionsKilled", "neutralMinionsKilled", "totalDamageDealtToChampions"]
    counters += [f"item{slot}" for slot in range(7)]
    for name in counters:
        del match["info"]["participants"][0][name]
    frame = timeline["info"]["frames"][0]["participantFrames"]["1"]
    for name in ["totalGold", "currentGold", "xp", "minionsKilled", "jungleMinionsKilled"]:
        del frame[name]
    frame["damageStats"] = {}
    frame["championStats"] = {"healthMax": 1}

    player = consume(RawKind.MATCH, deliver(RawKind.MATCH, match)).payload.info.participants[0]
    read = consume(RawKind.TIMELINE, deliver(RawKind.TIMELINE, timeline)).payload
    state = read.info.frames[0].participant_frames[1]

    dumped = player.model_dump(by_alias=True)
    assert {name: dumped[name] for name in counters} == dict.fromkeys(counters, 0)
    assert (state.total_gold, state.current_gold, state.xp) == (0, 0, 0)
    assert (state.minions_killed, state.jungle_minions_killed) == (0, 0)
    assert state.champion_stats.ability_power == 0
    assert state.damage_stats.total_damage_done_to_champions == 0


_PLAYER = ("info", "participants", 0)
_FRAME = ("info", "frames", 0, "participantFrames", "1")
_EVENT = ("info", "frames", 0, "events", 0)
REQUIRED: dict[RawKind, list[tuple[str | int, ...]]] = {
    RawKind.MATCH: [
        ("metadata", "matchId"),
        ("info", "platformId"),
        ("info", "queueId"),
        ("info", "gameVersion"),
        ("info", "gameStartTimestamp"),
        ("info", "gameDuration"),
        ("info", "participants"),
        (*_PLAYER, "participantId"),
        (*_PLAYER, "puuid"),
        (*_PLAYER, "teamId"),
        (*_PLAYER, "championId"),
        (*_PLAYER, "championName"),
        (*_PLAYER, "win"),
        (*_PLAYER, "gameEndedInEarlySurrender"),
        (*_PLAYER, "timePlayed"),
        (*_PLAYER, "champLevel"),
    ],
    RawKind.TIMELINE: [
        ("metadata", "matchId"),
        ("info", "frameInterval"),
        ("info", "frames"),
        (*_FRAME, "participantId"),
        (*_FRAME, "level"),
        (*_FRAME, "championStats"),
        (*_FRAME, "championStats", "healthMax"),
        (*_FRAME, "damageStats"),
        (*_EVENT, "type"),
        (*_EVENT, "timestamp"),
    ],
    RawKind.LEAGUE_ENTRIES: [(0, "puuid"), (0, "queueType"), (0, "tier"), (0, "rank")],
    RawKind.LEAGUE_APEX: [("tier",), ("queue",), ("entries",), ("entries", 0, "puuid")],
}


@pytest.mark.parametrize(
    ("kind", "path"),
    [(kind, path) for kind, paths in REQUIRED.items() for path in paths],
    ids=lambda value: ".".join(map(str, value)) if isinstance(value, tuple) else value,
)
def test_missing_required_field_is_rejected(  # CT-07
    kind: RawKind,
    path: tuple[str | int, ...],
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
) -> None:
    body = payload(kind)
    del _at(body, path[:-1])[path[-1]]
    written = deliver(kind, body)

    with pytest.raises(ValidationError):
        consume(kind, written)


def test_rejection_does_not_repeat_the_puuid(  # CT-07: el error acaba en logs
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
) -> None:
    body = payload(RawKind.MATCH)
    body["info"]["participants"][0]["puuid"] = [CANARY]
    written = deliver(RawKind.MATCH, body)

    with pytest.raises(ValidationError) as caught:
        consume(RawKind.MATCH, written)

    assert CANARY not in str(caught.value)


# ---------- sobre y archivo ----------


@pytest.mark.parametrize(  # CT-12
    "change", [('"version":1', '"version":2'), ('00Z","payload"', '00","payload"')]
)
def test_incompatible_envelope_is_rejected(
    change: tuple[str, str],
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
) -> None:
    path = deliver(RawKind.MATCH, payload(RawKind.MATCH))
    text = gzip.decompress(path.read_bytes()).decode()
    assert change[0] in text
    path.write_bytes(gzip.compress(text.replace(*change).encode()))

    with pytest.raises(ValidationError):
        consume(RawKind.MATCH, path)


@pytest.mark.parametrize(  # CT-13
    "damage",
    [lambda blob: blob[: len(blob) // 2], lambda blob: b"basura", lambda blob: b""],
    ids=["truncado", "basura", "vacio"],
)
def test_damaged_file_raises_value_error(
    damage: Callable[[bytes], bytes],
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
) -> None:
    path = deliver(RawKind.MATCH, payload(RawKind.MATCH))
    path.write_bytes(damage(path.read_bytes()))

    with pytest.raises(ValueError):
        consume(RawKind.MATCH, path)


def test_patch_of_a_stored_match_orders_as_numbers(  # CT-14
    payload: Callable[[RawKind], Any],
    deliver: Callable[..., Path],
    consume: Callable[[RawKind, Path], Any],
    tmp_path: Path,
) -> None:
    body = payload(RawKind.MATCH)
    match = consume(RawKind.MATCH, deliver(RawKind.MATCH, body)).payload

    patch = Patch.from_game_version(match.info.game_version)

    assert patch == Patch(16, 24)
    assert Patch.from_id(patch.patch_id) == patch
    assert Patch(16, 9) < Patch(16, 10)
    assert Patch(16, 9).patch_id < Patch(16, 10).patch_id


@pytest.mark.parametrize("version", ["", "16", "16.x", "a.b.c", "16.100"])
def test_bad_game_version_is_rejected(version: str) -> None:  # CT-14
    with pytest.raises(ValueError):
        Patch.from_game_version(version)


def test_fetched_at_keeps_its_instant(  # el elo se asigna por la fecha de la foto
    deliver: Callable[..., Path], consume: Callable[[RawKind, Path], Any]
) -> None:
    moment = datetime.fromisoformat("2026-12-19T23:30:00-05:00")
    kind = RawKind.LEAGUE_ENTRIES

    record = consume(kind, deliver(kind, [], fetched_at=moment))

    assert record.fetched_at == moment
