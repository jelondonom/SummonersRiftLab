"""Data Dragon (`static/ddragon/<patch_id>/`) -> tablas `champions` e `items`.

Los archivos los descarga `srl_ingestion`; aquí solo se leen los campos que usamos.
"""

from pathlib import Path

from pydantic import BaseModel, Field

from srl_data.rows import Row

SUMMONERS_RIFT = "11"


class _Stats(BaseModel):
    hp: float
    hpperlevel: float
    armor: float
    armorperlevel: float
    spellblock: float
    spellblockperlevel: float
    attackdamage: float
    attackdamageperlevel: float
    attackspeed: float
    attackspeedperlevel: float


class _Champion(BaseModel):
    id: str
    key: int
    name: str
    tags: list[str]
    stats: _Stats


class _Champions(BaseModel):
    data: dict[str, _Champion]


class _Gold(BaseModel):
    total: int


class _Item(BaseModel):
    name: str
    gold: _Gold
    maps: dict[str, bool] = Field(default_factory=dict)
    builds_from: list[int] = Field(default_factory=list, alias="from")
    into: list[int] = Field(default_factory=list)
    stats: dict[str, float] = Field(default_factory=dict)


class _Items(BaseModel):
    data: dict[int, _Item]


def static_folder(data_dir: Path, patch_id: int) -> Path:
    return data_dir / "static" / "ddragon" / str(patch_id)


def champion_rows(data_dir: Path, patch_id: int) -> list[Row]:
    text = (static_folder(data_dir, patch_id) / "champion.json").read_bytes()
    champions = sorted(_Champions.model_validate_json(text).data.values(), key=lambda c: c.key)
    # Data Dragon 16.24 trae 0 en todos: un 0 falso daría conclusiones falsas (ADR 0003).
    ad_growth_known = any(c.stats.attackdamageperlevel for c in champions)
    return [
        {
            "champion_id": c.key,
            "champion_key": c.id,
            "name": c.name,
            "tags": c.tags,
            "health": c.stats.hp,
            "health_per_level": c.stats.hpperlevel,
            "armor": c.stats.armor,
            "armor_per_level": c.stats.armorperlevel,
            "magic_resist": c.stats.spellblock,
            "magic_resist_per_level": c.stats.spellblockperlevel,
            "attack_damage": c.stats.attackdamage,
            "attack_damage_per_level": c.stats.attackdamageperlevel if ad_growth_known else None,
            "attack_speed": c.stats.attackspeed,
            "attack_speed_per_level": c.stats.attackspeedperlevel,
        }
        for c in champions
    ]


def item_rows(data_dir: Path, patch_id: int) -> list[Row]:
    text = (static_folder(data_dir, patch_id) / "item.json").read_bytes()
    items = _Items.model_validate_json(text).data
    return [
        {
            "item_id": item_id,
            "name": item.name,
            "gold_total": item.gold.total,
            "on_summoners_rift": item.maps.get(SUMMONERS_RIFT, False),
            "builds_from": item.builds_from,
            "builds_into": item.into,
            "health": item.stats.get("FlatHPPoolMod", 0.0),
            "ability_power": item.stats.get("FlatMagicDamageMod", 0.0),
            "attack_damage": item.stats.get("FlatPhysicalDamageMod", 0.0),
            "armor": item.stats.get("FlatArmorMod", 0.0),
            "magic_resist": item.stats.get("FlatSpellBlockMod", 0.0),
        }
        for item_id, item in sorted(items.items())
    ]
