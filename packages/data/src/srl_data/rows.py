"""Modelos de Riot -> filas de `clean/`. Funciones puras, sin disco."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from srl_schemas.match import Match, Perks
from srl_schemas.patch import Patch
from srl_schemas.timeline import Timeline, TimelineEvent

from srl_data.schemas import ROLES, TEAMS

Row = dict[str, Any]

# Añadir un tipo es cambiar esta lista y reconstruir (ADR 0003 §3).
KEPT_EVENTS = frozenset(
    {
        "ITEM_PURCHASED",
        "ITEM_SOLD",
        "ITEM_DESTROYED",
        "ITEM_UNDO",
        "LEVEL_UP",
        "SKILL_LEVEL_UP",
        "CHAMPION_KILL",
        "ELITE_MONSTER_KILL",
        "BUILDING_KILL",
    }
)

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_STYLE_ORDER = {"primaryStyle": 0, "subStyle": 1}


def started_at(match: Match) -> datetime:
    """Inicio de la partida en UTC."""
    return _EPOCH + timedelta(milliseconds=match.info.game_start_timestamp)


def match_row(match: Match, patch: Patch, ingested_at: datetime) -> Row:
    info = match.info
    return {
        "match_id": match.metadata.match_id,
        "patch": str(patch),
        "game_version": info.game_version,
        "queue_id": info.queue_id,
        "started_at": started_at(match),
        "duration_s": info.game_duration,
        "ingested_at": ingested_at,
    }


def _runes(perks: Perks) -> Row:
    """Árbol primario y secundario según `description`, no según su posición."""
    styles = sorted(perks.styles, key=lambda style: _STYLE_ORDER.get(style.description, 2))
    by_name = {style.description: style.style for style in styles}
    return {
        "perk_ids": [selection.perk for style in styles for selection in style.selections],
        "primary_style": by_name.get("primaryStyle", 0),
        "sub_style": by_name.get("subStyle", 0),
        "stat_offense": perks.stat_perks.offense,
        "stat_flex": perks.stat_perks.flex,
        "stat_defense": perks.stat_perks.defense,
    }


def participant_rows(
    match: Match,
    player_key: Callable[[str], str],
    tier: Callable[[str], tuple[str | None, float | None]],
) -> list[Row]:
    """El PUUID entra en `player_key` y `tier`, y no sale de aquí."""
    rows = []
    for p in match.info.participants:
        name, gap = tier(p.puuid)
        rows.append(
            {
                "match_id": match.metadata.match_id,
                "participant_id": p.participant_id,
                "player_key": player_key(p.puuid),
                "team_id": p.team_id,
                "champion_id": p.champion_id,
                "role": p.team_position if p.team_position in ROLES else None,
                "win": p.win,
                "tier": name,
                "tier_gap_days": gap,
                "champ_level": p.champ_level,
                "champ_experience": p.champ_experience,
                "kills": p.kills,
                "deaths": p.deaths,
                "assists": p.assists,
                "gold_earned": p.gold_earned,
                "damage_to_champions": p.total_damage_dealt_to_champions,
                "minions_killed": p.total_minions_killed,
                "jungle_minions_killed": p.neutral_minions_killed,
                **{f"item{n}": getattr(p, f"item{n}") for n in range(7)},
                **_runes(p.perks),
            }
        )
    return rows


def frame_rows(timeline: Timeline) -> list[Row]:
    """Una fila por jugador y frame. El último frame cae al terminar, no en un minuto exacto."""
    frames = timeline.info.frames
    rows = []
    for index, frame in enumerate(frames):
        for p in (frame.participant_frames or {}).values():
            stats = p.champion_stats
            rows.append(
                {
                    "match_id": timeline.metadata.match_id,
                    "participant_id": p.participant_id,
                    "frame_index": index,
                    "is_final": index == len(frames) - 1,
                    "timestamp_ms": frame.timestamp,
                    "total_gold": p.total_gold,
                    "current_gold": p.current_gold,
                    "xp": p.xp,
                    "level": p.level,
                    "minions_killed": p.minions_killed,
                    "jungle_minions_killed": p.jungle_minions_killed,
                    "cs": p.minions_killed + p.jungle_minions_killed,
                    "damage_to_champions": p.damage_stats.total_damage_done_to_champions,
                    "ability_power": stats.ability_power,
                    "armor": stats.armor,
                    "attack_damage": stats.attack_damage,
                    "attack_speed": stats.attack_speed,
                    "health_max": stats.health_max,
                    "magic_resist": stats.magic_resist,
                }
            )
    return rows


def _beneficiary(event: TimelineEvent) -> int | None:
    """Equipo que **se beneficia**. En `BUILDING_KILL`, Riot envía el dueño del edificio."""
    team = event.killer_team_id if event.type == "ELITE_MONSTER_KILL" else event.team_id
    if team not in TEAMS:  # p. ej. 300, neutral
        return None
    return sum(TEAMS) - team if event.type == "BUILDING_KILL" else team


def event_rows(timeline: Timeline) -> list[Row]:
    """Eventos que interesan, en el orden de Riot. El participante 0 (nadie) queda nulo."""
    events = [
        event
        for frame in timeline.info.frames
        for event in frame.events
        if event.type in KEPT_EVENTS
    ]
    return [
        {
            "match_id": timeline.metadata.match_id,
            "event_index": index,
            "timestamp_ms": event.timestamp,
            "type": event.type,
            "participant_id": event.participant_id or None,
            "killer_id": event.killer_id or None,
            "victim_id": event.victim_id or None,
            "assist_ids": event.assisting_participant_ids,
            "item_id": event.item_id,
            "before_id": event.before_id,
            "after_id": event.after_id,
            "level": event.level,
            "skill_slot": event.skill_slot,
            "team_id": _beneficiary(event),
            "monster_type": event.monster_type,
            "monster_sub_type": event.monster_sub_type,
            "building_type": event.building_type,
            "tower_type": event.tower_type,
        }
        for index, event in enumerate(events)
    ]
