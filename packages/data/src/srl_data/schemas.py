"""Columnas de `clean/` (ADR 0003 §3).

Cada columna se declara una sola vez; de ahí salen el esquema pandera (nulos, rangos y claves) y
el de Arrow (tipos en el Parquet). Los rangos se comprueban **antes** de convertir a un entero más
pequeño, porque esa conversión recortaría un valor imposible sin avisar.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import pandas as pd
import pandera.pandas as pa
import pyarrow

from srl_data.layout import CleanTable

ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
TEAMS = (100, 200)
QUEUES = (420, 440)
TIERS = (
    *("IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND"),
    *("MASTER", "GRANDMASTER", "CHALLENGER"),
)

_INT_LIMITS = {"int8": 127, "int16": 32_767, "int32": 2_147_483_647}
_LIST_LIMITS = {"list_int8": 10, "list_int32": 2_147_483_647}  # list_int8 = participant_id
_PANDAS = {
    "int8": "Int64",
    "int16": "Int64",
    "int32": "Int64",
    "float32": "float64",
    "bool": "bool",
    "timestamp": "datetime64[us, UTC]",
    "str": "object",
    "list_int8": "object",
    "list_int32": "object",
    "list_str": "object",
}
_ARROW = {
    "int8": pyarrow.int8(),
    "int16": pyarrow.int16(),
    "int32": pyarrow.int32(),
    "float32": pyarrow.float32(),
    "bool": pyarrow.bool_(),
    "timestamp": pyarrow.timestamp("us", tz="UTC"),
    "str": pyarrow.string(),
    "list_int8": pyarrow.list_(pyarrow.int8()),
    "list_int32": pyarrow.list_(pyarrow.int32()),
    "list_str": pyarrow.list_(pyarrow.string()),
}


@dataclass(frozen=True, slots=True)
class Column:
    """Una columna. `signed` permite negativos; el resto de números empieza en 0."""

    name: str
    kind: str
    nullable: bool = False
    low: int | None = None
    high: int | None = None
    values: tuple[Any, ...] | None = None
    signed: bool = False


@dataclass(frozen=True, slots=True)
class Table:
    """Columnas y clave de una tabla."""

    columns: tuple[Column, ...]
    key: tuple[str, ...]


def _many(kind: str, *names: str, nullable: bool = False) -> tuple[Column, ...]:
    return tuple(Column(name, kind, nullable=nullable) for name in names)


_PARTICIPANT_ID = Column("participant_id", "int8", low=1, high=10)

TABLES: Mapping[CleanTable, Table] = {
    CleanTable.MATCHES: Table(
        (
            Column("match_id", "str"),
            Column("patch", "str"),
            Column("game_version", "str"),
            Column("queue_id", "int16", values=QUEUES),
            Column("started_at", "timestamp"),
            Column("duration_s", "int32"),
            Column("ingested_at", "timestamp"),
        ),
        key=("match_id",),
    ),
    CleanTable.PARTICIPANTS: Table(
        (
            Column("match_id", "str"),
            _PARTICIPANT_ID,
            Column("player_key", "str"),
            Column("team_id", "int16", values=TEAMS),
            Column("champion_id", "int32"),
            Column("role", "str", nullable=True, values=ROLES),
            Column("win", "bool"),
            Column("tier", "str", nullable=True, values=TIERS),
            Column("tier_gap_days", "float32", nullable=True),
            Column("champ_level", "int16"),
            Column("champ_experience", "int32"),
            *_many("int16", "kills", "deaths", "assists"),
            *_many("int32", "gold_earned", "damage_to_champions"),
            *_many("int16", "minions_killed", "jungle_minions_killed"),
            *_many("int32", *(f"item{slot}" for slot in range(7))),
            Column("perk_ids", "list_int32"),
            *_many("int32", "primary_style", "sub_style"),
            *_many("int32", "stat_offense", "stat_flex", "stat_defense"),
        ),
        key=("match_id", "participant_id"),
    ),
    CleanTable.FRAMES: Table(
        (
            Column("match_id", "str"),
            _PARTICIPANT_ID,
            Column("frame_index", "int16"),
            Column("is_final", "bool"),
            Column("timestamp_ms", "int32"),
            Column("total_gold", "int32"),
            Column("current_gold", "int32", signed=True),
            Column("xp", "int32"),
            Column("level", "int8", low=1),
            *_many("int16", "minions_killed", "jungle_minions_killed", "cs"),
            *_many("int32", "damage_to_champions", "ability_power"),
            Column("armor", "int32", signed=True),  # las reducciones pueden dejarla negativa
            *_many("int32", "attack_damage", "attack_speed", "health_max"),
            Column("magic_resist", "int32", signed=True),
        ),
        key=("match_id", "participant_id", "frame_index"),
    ),
    CleanTable.EVENTS: Table(
        (
            Column("match_id", "str"),
            Column("event_index", "int32"),
            Column("timestamp_ms", "int32"),
            Column("type", "str"),
            *(
                Column(name, "int8", nullable=True, low=1, high=10)
                for name in ("participant_id", "killer_id", "victim_id")
            ),
            Column("assist_ids", "list_int8", nullable=True),
            *_many("int32", "item_id", "before_id", "after_id", nullable=True),
            *_many("int8", "level", "skill_slot", nullable=True),
            Column("team_id", "int16", nullable=True, values=TEAMS),
            *_many(
                "str",
                *("monster_type", "monster_sub_type", "building_type", "tower_type"),
                nullable=True,
            ),
        ),
        key=("match_id", "event_index"),
    ),
    CleanTable.CHAMPIONS: Table(
        (
            Column("champion_id", "int32"),
            Column("champion_key", "str"),
            Column("name", "str"),
            Column("tags", "list_str"),
            *_many("float32", "health", "health_per_level", "armor", "armor_per_level"),
            *_many("float32", "magic_resist", "magic_resist_per_level", "attack_damage"),
            Column("attack_damage_per_level", "float32", nullable=True),
            *_many("float32", "attack_speed", "attack_speed_per_level"),
        ),
        key=("champion_id",),
    ),
    CleanTable.ITEMS: Table(
        (
            Column("item_id", "int32"),
            Column("name", "str"),
            Column("gold_total", "int32"),
            Column("on_summoners_rift", "bool"),
            *_many("list_int32", "builds_from", "builds_into"),
            *_many("float32", "health", "ability_power", "attack_damage", "armor", "magic_resist"),
        ),
        key=("item_id",),
    ),
}


def _checks(column: Column) -> list[pa.Check]:
    if column.kind in _LIST_LIMITS:
        # Un elemento que no quepa rompería la conversión a Arrow a mitad de la escritura.
        top = _LIST_LIMITS[column.kind]
        within = pa.Check(
            lambda items: all(0 <= item <= top for item in items),
            element_wise=True,
            name="elementos_en_rango",
        )
        return [within]
    if column.values is not None:
        return [pa.Check.isin(column.values)]
    if column.kind not in _INT_LIMITS:
        return []
    top = _INT_LIMITS[column.kind]
    low = column.low if column.low is not None else (-top if column.signed else 0)
    return [pa.Check.in_range(low, column.high if column.high is not None else top)]


def pandera_schema(table: CleanTable) -> pa.DataFrameSchema:
    """Esquema de validación. `strict` impide que se cuele una columna sin documentar."""
    spec = TABLES[table]
    return pa.DataFrameSchema(
        {
            column.name: pa.Column(
                _PANDAS[column.kind], checks=_checks(column), nullable=column.nullable
            )
            for column in spec.columns
        },
        unique=list(spec.key),
        strict=True,
    )


def arrow_schema(table: CleanTable) -> pyarrow.Schema:
    """Tipos con los que se escribe el Parquet."""
    return pyarrow.schema(
        [
            pyarrow.field(column.name, _ARROW[column.kind], column.nullable)
            for column in TABLES[table].columns
        ]
    )


def to_frame(table: CleanTable, rows: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """DataFrame con los tipos previos a validar, también cuando no hay filas."""
    return pd.DataFrame(
        {
            column.name: pd.Series([row[column.name] for row in rows], dtype=_PANDAS[column.kind])
            for column in TABLES[table].columns
        }
    )


def to_arrow(table: CleanTable, frame: pd.DataFrame) -> pyarrow.Table:
    """Convierte un DataFrame ya validado."""
    return pyarrow.Table.from_pandas(frame, schema=arrow_schema(table), preserve_index=False)
