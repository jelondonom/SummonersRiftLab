"""DTOs de Riot: nombres, obligatorios, valores por defecto y errores sin datos."""

from copy import deepcopy
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError
from srl_schemas.account import Account
from srl_schemas.league import ApexLeague, LeagueEntry
from srl_schemas.match import Match, MatchInfo, MatchParticipant, Perks
from srl_schemas.platform import Platform
from srl_schemas.timeline import (
    ChampionStats,
    DamageStats,
    ParticipantFrame,
    Timeline,
    TimelineEvent,
)


def _aliases(model: type[BaseModel]) -> set[str]:
    return {field.alias or name for name, field in model.model_fields.items()}


# Un alias mal generado no falla: el contador valdría 0 siempre. Por eso se fijan aquí.
@pytest.mark.parametrize(
    ("model", "expected"),
    [
        (
            MatchParticipant,
            "participantId puuid teamId championId championName win gameEndedInEarlySurrender "
            "timePlayed champLevel teamPosition champExperience kills deaths assists goldEarned "
            "totalMinionsKilled neutralMinionsKilled totalDamageDealtToChampions item0 item1 "
            "item2 item3 item4 item5 item6 perks",
        ),
        (
            MatchInfo,
            "platformId queueId gameVersion gameStartTimestamp gameDuration endOfGameResult "
            "participants",
        ),
        (Perks, "statPerks styles"),
        (
            ParticipantFrame,
            "participantId level championStats damageStats totalGold currentGold xp "
            "minionsKilled jungleMinionsKilled",
        ),
        (ChampionStats, "healthMax abilityPower armor attackDamage attackSpeed magicResist"),
        (DamageStats, "totalDamageDoneToChampions"),
        (
            TimelineEvent,
            "type timestamp participantId itemId beforeId afterId level skillSlot levelUpType "
            "killerId victimId assistingParticipantIds teamId killerTeamId monsterType "
            "monsterSubType buildingType towerType",
        ),
        (LeagueEntry, "puuid queueType tier rank"),
        (Account, "puuid gameName tagLine"),
    ],
)
def test_aliases_are_riot_names(model: type[BaseModel], expected: str) -> None:
    assert _aliases(model) == set(expected.split())


def test_match(match_payload: dict[str, Any]) -> None:
    match = Match.model_validate(match_payload)
    first = match.info.participants[0]

    assert match.info.platform_id == "LA1"
    assert len(match.info.participants) == 10
    assert first.total_damage_dealt_to_champions == 21000
    assert first.perks.stat_perks.offense == 5008
    assert [style.selections[0].perk for style in first.perks.styles] == [8005, 8139]
    assert not hasattr(first, "challenges")


def test_timeline(timeline_payload: dict[str, Any]) -> None:
    timeline = Timeline.model_validate(timeline_payload)
    first, second = timeline.info.frames

    assert first.timestamp == 0
    assert first.events == []
    assert first.participant_frames is not None
    assert sorted(first.participant_frames) == list(range(1, 11))
    assert first.participant_frames[1].champion_stats.health_max == 700
    assert second.events[1].assisting_participant_ids == [3, 4]
    assert second.events[2].type == "EVENTO_NUEVO_DE_RIOT"


def test_league_ignores_points_and_results(
    league_entries_payload: list[dict[str, Any]], apex_payload: dict[str, Any]
) -> None:
    entry = LeagueEntry.model_validate(league_entries_payload[0])
    apex = ApexLeague.model_validate(apex_payload)

    assert set(entry.model_dump()) == {"puuid", "queue_type", "tier", "rank"}
    assert set(apex.entries[0].model_dump()) == {"puuid"}


def test_account_without_name() -> None:
    assert Account.model_validate({"puuid": "puuid-1"}).game_name is None


def test_omitted_counters_are_zero(match_payload: dict[str, Any]) -> None:
    participant = match_payload["info"]["participants"][0]
    for key in ("kills", "goldEarned", "item0", "teamPosition", "perks"):
        del participant[key]

    parsed = MatchParticipant.model_validate(participant)

    assert (parsed.kills, parsed.gold_earned, parsed.item0, parsed.team_position) == (0, 0, 0, "")
    assert parsed.perks.styles == []
    assert parsed.perks.stat_perks.flex == 0


@pytest.mark.parametrize(
    "missing",
    [
        "participantId",
        "puuid",
        "teamId",
        "championId",
        "championName",
        "win",
        "gameEndedInEarlySurrender",
        "timePlayed",
        "champLevel",
    ],
)
def test_participant_required_fields(match_payload: dict[str, Any], missing: str) -> None:
    participant = match_payload["info"]["participants"][0]
    del participant[missing]

    with pytest.raises(ValidationError):
        MatchParticipant.model_validate(participant)


@pytest.mark.parametrize(
    "path",
    [
        ("metadata", "matchId"),
        ("info", "platformId"),
        ("info", "queueId"),
        ("info", "gameVersion"),
        ("info", "gameStartTimestamp"),
        ("info", "gameDuration"),
        ("info", "participants"),
    ],
)
def test_match_required_fields(match_payload: dict[str, Any], path: tuple[str, str]) -> None:
    broken = deepcopy(match_payload)
    del broken[path[0]][path[1]]

    with pytest.raises(ValidationError):
        Match.model_validate(broken)


@pytest.mark.parametrize("missing", ["participantId", "level", "championStats", "damageStats"])
def test_frame_required_fields(timeline_payload: dict[str, Any], missing: str) -> None:
    frame = timeline_payload["info"]["frames"][0]["participantFrames"]["1"]
    del frame[missing]

    with pytest.raises(ValidationError):
        ParticipantFrame.model_validate(frame)


def test_wrong_type_fails(match_payload: dict[str, Any]) -> None:
    match_payload["info"]["queueId"] = "no-es-un-numero"

    with pytest.raises(ValidationError):
        Match.model_validate(match_payload)


def test_error_text_hides_input(match_payload: dict[str, Any]) -> None:
    match_payload["info"]["participants"][0]["puuid"] = ["puuid-canario"]

    with pytest.raises(ValidationError) as raised:
        Match.model_validate(match_payload)

    assert "puuid-canario" not in str(raised.value)


def test_models_are_frozen() -> None:
    account = Account(puuid="puuid-1")

    with pytest.raises(ValidationError):
        account.puuid = "puuid-2"


def test_platforms() -> None:
    assert [platform.value for platform in Platform] == ["la1", "la2"]


@pytest.mark.parametrize(
    "model",
    [
        LeagueEntry(puuid="canario", queue_type="RANKED_SOLO_5x5", tier="EMERALD", rank="II"),
        ApexLeague.model_validate(
            {"tier": "MASTER", "queue": "RANKED_SOLO_5x5", "entries": [{"puuid": "canario"}]}
        ),
        Account(puuid="canario", game_name="canario", tag_line="canario"),
    ],
)
def test_repr_hides_personal_data(model: BaseModel) -> None:
    assert "canario" not in repr(model)
    assert "canario" not in str(model)


def test_repr_of_match_hides_puuid(match_payload: dict[str, Any]) -> None:
    match = Match.model_validate(match_payload)

    assert "puuid-1" not in repr(match)
    assert "puuid-1" not in str(match)
