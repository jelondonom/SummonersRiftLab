"""Fixtures sintéticos, escritos a mano. Ningún dato es de un jugador real.

Van en camelCase, como los manda Riot, e incluyen campos personales y campos que no
modelamos para comprobar que se redactan o se ignoran.
"""

from typing import Any

import pytest

MATCH_ID = "LA1_0000000001"


def _participant(number: int) -> dict[str, Any]:
    return {
        "participantId": number,
        "puuid": f"puuid-{number}",
        "teamId": 100 if number <= 5 else 200,
        "championId": number,
        "championName": f"Campeon{number}",
        "win": number <= 5,
        "gameEndedInEarlySurrender": False,
        "timePlayed": 1800,
        "champLevel": 16,
        "teamPosition": "TOP",
        "champExperience": 15000,
        "kills": 3,
        "deaths": 2,
        "assists": 7,
        "goldEarned": 12000,
        "totalMinionsKilled": 180,
        "neutralMinionsKilled": 12,
        "totalDamageDealtToChampions": 21000,
        "item0": 1055,
        "item1": 3031,
        "item2": 3006,
        "item3": 0,
        "item4": 0,
        "item5": 0,
        "item6": 3340,
        "perks": {
            "statPerks": {"offense": 5008, "flex": 5008, "defense": 5001},
            "styles": [
                {
                    "description": "primaryStyle",
                    "style": 8000,
                    "selections": [{"perk": 8005, "var1": 10, "var2": 0, "var3": 0}],
                },
                {"description": "subStyle", "style": 8100, "selections": [{"perk": 8139}]},
            ],
        },
        # Personales: se redactan
        "riotIdGameName": "Nombre Inventado",
        "riotIdTagline": "XXX",
        "summonerId": "id-inventado",
        "PlayerBehavior": {"wasSevereTransgressor": False},
        # No modelado: se ignora
        "challenges": {"kda": 5.0},
    }


def _participant_frame(number: int) -> dict[str, Any]:
    return {
        "participantId": number,
        "level": 2,
        "totalGold": 700,
        "currentGold": 200,
        "xp": 400,
        "minionsKilled": 8,
        "jungleMinionsKilled": 0,
        "championStats": {
            "healthMax": 700,
            "abilityPower": 9,
            "armor": 35,
            "attackDamage": 68,
            "attackSpeed": 108,
            "magicResist": 32,
            "movementSpeed": 345,
        },
        "damageStats": {"totalDamageDoneToChampions": 120},
        "position": {"x": 100, "y": 200},
    }


@pytest.fixture
def match_payload() -> dict[str, Any]:
    return {
        "metadata": {
            "matchId": MATCH_ID,
            "participants": [f"puuid-{n}" for n in range(1, 11)],
        },
        "info": {
            "platformId": "LA1",
            "queueId": 420,
            "gameVersion": "16.24.712.1234",
            "gameStartTimestamp": 1_797_000_000_000,
            "gameDuration": 1800,
            "endOfGameResult": "GameComplete",
            "participants": [_participant(n) for n in range(1, 11)],
        },
    }


@pytest.fixture
def timeline_payload() -> dict[str, Any]:
    return {
        "metadata": {"matchId": MATCH_ID},
        "info": {
            "frameInterval": 60000,
            "frames": [
                {
                    # Primer frame: Riot puede omitir timestamp por valer 0.
                    "participantFrames": {str(n): _participant_frame(n) for n in range(1, 11)},
                },
                {
                    "timestamp": 60021,
                    "participantFrames": {str(n): _participant_frame(n) for n in range(1, 11)},
                    "events": [
                        {
                            "type": "ITEM_PURCHASED",
                            "timestamp": 1500,
                            "participantId": 1,
                            "itemId": 1055,
                        },
                        {
                            "type": "BUILDING_KILL",
                            "timestamp": 59000,
                            "killerId": 2,
                            "teamId": 200,
                            "buildingType": "TOWER_BUILDING",
                            "towerType": "OUTER_TURRET",
                            "assistingParticipantIds": [3, 4],
                        },
                        {"type": "EVENTO_NUEVO_DE_RIOT", "timestamp": 59500, "campoNuevo": 1},
                    ],
                },
            ],
        },
    }


@pytest.fixture
def league_entries_payload() -> list[dict[str, Any]]:
    return [
        {
            "puuid": f"puuid-{number}",
            "queueType": "RANKED_SOLO_5x5",
            "tier": "EMERALD",
            "rank": "II",
            "summonerId": "id-inventado",
            "leaguePoints": 40,
            "wins": 10,
            "losses": 9,
        }
        for number in (1, 2)
    ]


@pytest.fixture
def apex_payload() -> dict[str, Any]:
    return {
        "tier": "MASTER",
        "queue": "RANKED_SOLO_5x5",
        "name": "Liga inventada",
        "entries": [{"puuid": "puuid-1", "leaguePoints": 100}],
    }
