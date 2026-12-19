"""Partidas inventadas con las tablas `clean.*` del ADR 0003 §3.

Sirven para probar consultas y notebooks sin datos de Riot. Los campeones e ítems son ficticios:
ninguna cifra de aquí describe el juego real. Con datos reales se usa `srl_data.store.connect`,
que entrega una conexión con las mismas vistas.
"""

from typing import Any

import duckdb
import numpy as np
import pandas as pd

ROLES = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
CHAMPIONS_PER_ROLE = 5
COMPLETED_ITEMS = tuple(range(9001, 9009))  # con receta y caros
COMPONENT_ITEM = 1001  # barato y sin receta
ITEM_COST = 3000

# Ritmo medio por minuto de cada rol, en el orden de ROLES.
GOLD_RATE = np.array([390.0, 380.0, 400.0, 420.0, 280.0])
CS_RATE = np.array([6.5, 5.5, 7.0, 7.5, 1.2])
XP_RATE = np.array([560.0, 480.0, 550.0, 430.0, 380.0])
DAMAGE_RATE = np.array([600.0, 450.0, 750.0, 700.0, 300.0])
# XP acumulada para llegar a los niveles 2 a 18.
LEVEL_XP = np.array(
    [
        *(280, 660, 1140, 1720, 2400, 3180, 4060, 5040, 6120),
        *(7300, 8580, 9960, 11440, 13020, 14700, 16480, 18360),
    ]
)

# Copia ejecutable de las tablas del ADR: si una columna no encaja en tipo o nulos, la carga falla.
# `platform` y `patch_id` salen de la ruta en el Parquet; aquí son columnas normales.
DDL = """
CREATE SCHEMA clean;
CREATE TABLE clean.matches (
    platform VARCHAR NOT NULL, patch_id BIGINT NOT NULL, match_id VARCHAR NOT NULL,
    patch VARCHAR NOT NULL, game_version VARCHAR NOT NULL, queue_id SMALLINT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL, duration_s INTEGER NOT NULL, ingested_at TIMESTAMPTZ NOT NULL);
CREATE TABLE clean.participants (
    platform VARCHAR NOT NULL, patch_id BIGINT NOT NULL, match_id VARCHAR NOT NULL,
    participant_id TINYINT NOT NULL, player_key VARCHAR NOT NULL, team_id SMALLINT NOT NULL,
    champion_id INTEGER NOT NULL, role VARCHAR, win BOOLEAN NOT NULL, tier VARCHAR,
    tier_gap_days FLOAT, champ_level SMALLINT NOT NULL, champ_experience INTEGER NOT NULL,
    kills SMALLINT NOT NULL, deaths SMALLINT NOT NULL, assists SMALLINT NOT NULL,
    gold_earned INTEGER NOT NULL, damage_to_champions INTEGER NOT NULL,
    minions_killed SMALLINT NOT NULL, jungle_minions_killed SMALLINT NOT NULL,
    item0 INTEGER NOT NULL, item1 INTEGER NOT NULL, item2 INTEGER NOT NULL, item3 INTEGER NOT NULL,
    item4 INTEGER NOT NULL, item5 INTEGER NOT NULL, item6 INTEGER NOT NULL);
CREATE TABLE clean.frames (
    platform VARCHAR NOT NULL, patch_id BIGINT NOT NULL, match_id VARCHAR NOT NULL,
    participant_id TINYINT NOT NULL, frame_index SMALLINT NOT NULL, is_final BOOLEAN NOT NULL,
    timestamp_ms INTEGER NOT NULL, total_gold INTEGER NOT NULL, current_gold INTEGER NOT NULL,
    xp INTEGER NOT NULL, level TINYINT NOT NULL, minions_killed SMALLINT NOT NULL,
    jungle_minions_killed SMALLINT NOT NULL, cs SMALLINT NOT NULL,
    damage_to_champions INTEGER NOT NULL, ability_power INTEGER NOT NULL, armor INTEGER NOT NULL,
    attack_damage INTEGER NOT NULL, attack_speed INTEGER NOT NULL, health_max INTEGER NOT NULL,
    magic_resist INTEGER NOT NULL);
CREATE TABLE clean.events (
    platform VARCHAR NOT NULL, patch_id BIGINT NOT NULL, match_id VARCHAR NOT NULL,
    event_index INTEGER NOT NULL, timestamp_ms INTEGER NOT NULL, type VARCHAR NOT NULL,
    participant_id TINYINT, killer_id TINYINT, victim_id TINYINT, assist_ids TINYINT[],
    item_id INTEGER, before_id INTEGER, after_id INTEGER, level TINYINT, skill_slot TINYINT,
    team_id SMALLINT, monster_type VARCHAR, monster_sub_type VARCHAR, building_type VARCHAR,
    tower_type VARCHAR);
CREATE TABLE clean.champions (
    patch_id BIGINT NOT NULL, champion_id INTEGER NOT NULL, champion_key VARCHAR NOT NULL,
    name VARCHAR NOT NULL, tags VARCHAR[]);
CREATE TABLE clean.items (
    patch_id BIGINT NOT NULL, item_id INTEGER NOT NULL, name VARCHAR NOT NULL,
    gold_total INTEGER NOT NULL, on_summoners_rift BOOLEAN NOT NULL,
    builds_from INTEGER[], builds_into INTEGER[]);
"""


def synthetic_clean(
    matches: int = 300, *, seed: int = 0, patch_ids: tuple[int, ...] = (1622, 1623, 1624)
) -> duckdb.DuckDBPyConnection:
    """DuckDB en memoria con `matches` partidas. Misma semilla, mismos datos.

    Tiene señal conocida, para comprobar que las features la recuperan:
    - El equipo con más ventaja de oro gana más a menudo.
    - En cada rol, el primer campeón va fuerte al principio y el último escala.
    """
    if matches < 1:
        raise ValueError("matches debe ser al menos 1")
    rng = np.random.default_rng(seed)
    header = _matches(rng, matches, patch_ids)
    players = _participants(rng, header)
    frames = _frames(rng, header, players)
    events = _events(rng, players, frames)
    players = _add_final_stats(players, frames, events)

    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.execute(DDL)
    champions, items = _static(patch_ids)
    # BY NAME: las columnas que un evento no usa quedan nulas. Las auxiliares se quitan antes.
    load = {
        "INSERT INTO clean.matches BY NAME SELECT * FROM source": header,
        "INSERT INTO clean.participants BY NAME SELECT * FROM source": players,
        "INSERT INTO clean.frames BY NAME SELECT * FROM source": frames,
        "INSERT INTO clean.events BY NAME SELECT * FROM source": events,
        "INSERT INTO clean.champions BY NAME SELECT * FROM source": champions,
        "INSERT INTO clean.items BY NAME SELECT * FROM source": items,
    }
    for statement, frame in load.items():
        visible = frame[[c for c in frame.columns if not c.startswith("_")]]
        con.register("source", visible)
        con.execute(statement)
        con.unregister("source")
    return con


def _matches(rng: np.random.Generator, n: int, patch_ids: tuple[int, ...]) -> pd.DataFrame:
    patch_id = rng.choice(patch_ids, n)
    platform = rng.choice(["la1", "la2"], n)
    minutes = np.clip(rng.normal(29, 6, n), 16, 48).astype(int)
    started = pd.Timestamp("2026-11-01", tz="UTC") + pd.to_timedelta(
        (patch_id - min(patch_ids)) * 14 * 24 * 60 + rng.integers(0, 14 * 24 * 60, n), unit="min"
    )
    patch = [f"{p // 100}.{p % 100}" for p in patch_id]
    return pd.DataFrame(
        {
            "platform": platform,
            "patch_id": patch_id,
            "match_id": [f"{p.upper()}_{i:06d}" for i, p in enumerate(platform)],
            "patch": patch,
            "game_version": [f"{p}.100.1" for p in patch],
            "queue_id": rng.choice([420, 440], n, p=[0.8, 0.2]),
            "started_at": started,
            # Nunca un minuto exacto: el último frame cae entre dos minutos.
            "duration_s": minutes * 60 + rng.integers(5, 55, n),
            "ingested_at": started + pd.Timedelta(days=1),
            "_minutes": minutes,
            "_blue_strength": rng.normal(0, 1, n),
        }
    )


def _participants(rng: np.random.Generator, header: pd.DataFrame) -> pd.DataFrame:
    n = len(header)
    out = header.loc[header.index.repeat(10), ["platform", "patch_id", "match_id"]]
    out = out.reset_index(drop=True)
    slot = np.tile(np.arange(10), n)
    role_index = slot % 5
    blue = slot < 5

    # Dos campeones distintos por rol y partida, como en una selección real.
    first = rng.integers(0, CHAMPIONS_PER_ROLE, (n, 5))
    second = (first + rng.integers(1, CHAMPIONS_PER_ROLE, (n, 5))) % CHAMPIONS_PER_ROLE
    rank = np.concatenate([first, second], axis=1).ravel()

    # Diez jugadores distintos por partida.
    pool = max(20, 3 * n)
    player = (np.repeat(rng.integers(0, pool, n), 10) + slot) % pool

    strength = np.repeat(header["_blue_strength"].to_numpy(), 10)
    blue_wins = rng.random(n) < 1 / (1 + np.exp(-1.6 * header["_blue_strength"].to_numpy()))
    tiers = ["EMERALD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER", None]
    tier = rng.choice(np.array(tiers, dtype=object), 10 * n, p=[0.5, 0.25, 0.07, 0.02, 0.01, 0.15])
    roles = np.array(ROLES, dtype=object)[role_index]
    roles[rng.random(10 * n) < 0.005] = None  # Riot a veces no asigna rol

    out["participant_id"] = slot + 1
    out["player_key"] = [f"{p:016x}" for p in player]
    out["team_id"] = np.where(blue, 100, 200)
    out["champion_id"] = role_index * CHAMPIONS_PER_ROLE + rank + 1
    out["role"] = roles
    out["win"] = blue == np.repeat(blue_wins, 10)
    out["tier"] = tier
    gap = pd.Series(rng.uniform(0, 14, 10 * n))
    out["tier_gap_days"] = gap.where(pd.notna(pd.Series(tier)))
    out["_role_index"] = role_index
    out["_advantage"] = np.where(blue, strength, -strength)
    # De -1 (fuerte al principio) a +1 (escala).
    out["_scaling"] = 2 * rank / (CHAMPIONS_PER_ROLE - 1) - 1
    out["_minutes"] = np.repeat(header["_minutes"].to_numpy(), 10)
    out["_duration_ms"] = np.repeat(header["duration_s"].to_numpy(), 10) * 1000
    return out


def _frames(rng: np.random.Generator, header: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """Minutos 0..M y un frame final al terminar la partida."""
    count = players["_minutes"].to_numpy() + 2
    row = np.repeat(np.arange(len(players)), count)
    start = np.cumsum(count) - count
    index = np.arange(count.sum()) - np.repeat(start, count)
    minutes = players["_minutes"].to_numpy()[row]
    is_final = index == minutes + 1
    role = players["_role_index"].to_numpy()[row]

    # Cuánto dura el tramo que termina en este frame, en minutos.
    span = np.where(is_final, players["_duration_ms"].to_numpy()[row] / 60_000 - minutes, 1.0)
    span[index == 0] = 0.0
    pace = 1 + 0.06 * players["_advantage"].to_numpy()[row]
    pace = pace + 0.15 * players["_scaling"].to_numpy()[row] * (index - 15) / 15
    pace = np.clip(pace, 0.2, None) * span

    def accumulate(rate: np.ndarray[Any, Any], noise: float) -> np.ndarray[Any, Any]:
        """Suma por participante. Las ganancias no son negativas: el total nunca baja."""
        gain = np.maximum(0, rng.normal(1, noise, len(row))) * rate[role] * pace
        total = np.cumsum(gain)
        result: np.ndarray[Any, Any] = total - np.repeat(total[start] - gain[start], count)
        return result

    cs = accumulate(CS_RATE, 0.35).astype(int)
    jungle = np.where(role == 1, (cs * 0.85).astype(int), (cs * 0.05).astype(int))
    gold = 500 + accumulate(GOLD_RATE, 0.3).astype(int)
    xp = accumulate(XP_RATE, 0.2).astype(int)
    level = np.searchsorted(LEVEL_XP, xp, side="right") + 1

    out = players.loc[row, ["platform", "patch_id", "match_id", "participant_id"]]
    out = out.reset_index(drop=True)
    out["frame_index"] = index
    out["is_final"] = is_final
    # Los frames reales se retrasan unos ms respecto al minuto exacto.
    final_ms = players["_duration_ms"].to_numpy()[row]
    out["timestamp_ms"] = np.where(is_final, final_ms, index * 60_000 + index * 12)
    out["total_gold"] = gold
    out["current_gold"] = gold % ITEM_COST
    out["xp"] = xp
    out["level"] = level
    out["minions_killed"] = cs - jungle
    out["jungle_minions_killed"] = jungle
    out["cs"] = cs
    out["damage_to_champions"] = accumulate(DAMAGE_RATE, 0.5).astype(int)
    items = gold // ITEM_COST
    out["ability_power"] = np.where(role == 2, items * 90, 0)
    out["armor"] = 30 + 4 * level
    out["attack_damage"] = 60 + 3 * level + np.where(role == 2, 0, items * 45)
    out["attack_speed"] = 100 + 2 * level
    out["health_max"] = 600 + 100 * level
    out["magic_resist"] = 32 + level
    return out


def _events(rng: np.random.Generator, players: pd.DataFrame, frames: pd.DataFrame) -> pd.DataFrame:
    keys = ["platform", "patch_id", "match_id"]
    previous = frames.groupby(["match_id", "participant_id"], sort=False)[
        ["timestamp_ms", "level", "total_gold"]
    ].shift(fill_value=0)

    def inside(rows: pd.DataFrame, fraction: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        """Instante dentro del tramo que termina en cada frame; nunca en sus bordes."""
        before = previous.loc[rows.index, "timestamp_ms"].to_numpy()
        width = rows["timestamp_ms"].to_numpy() - before - 2
        moment: np.ndarray[Any, Any] = (before + 1 + fraction * width).astype(int)
        return moment

    parts: list[pd.DataFrame] = []

    # Subidas de nivel: una por nivel ganado, en orden dentro del tramo.
    gained = (frames["level"] - previous["level"]).where(frames["frame_index"] > 0, 0)
    ups = frames.loc[frames.index.repeat(gained)]
    step = ups.groupby(level=0).cumcount().to_numpy() + 1
    level_up = ups[[*keys, "participant_id"]].assign(
        type="LEVEL_UP",
        timestamp_ms=inside(ups, step / (gained.loc[ups.index].to_numpy() + 1)),
        level=previous.loc[ups.index, "level"].to_numpy() + step,
    )
    parts.append(level_up)

    # Un ítem completo cada ITEM_COST de oro. A veces se compra, se deshace y se repite.
    owned = frames["total_gold"] // ITEM_COST
    bought = frames.loc[(owned > previous["total_gold"] // ITEM_COST) & (owned <= 6)]
    item = np.array(COMPLETED_ITEMS)[
        (bought["participant_id"].to_numpy() + owned.loc[bought.index].to_numpy()) % 8
    ]
    base = bought[[*keys, "participant_id"]]
    parts.append(
        base.assign(
            type="ITEM_PURCHASED", timestamp_ms=inside(bought, _at(0.5, bought)), item_id=item
        )
    )
    undone = rng.random(len(bought)) < 0.05
    again = bought[undone]
    parts.append(
        base[undone].assign(
            type="ITEM_PURCHASED", timestamp_ms=inside(again, _at(0.2, again)), item_id=item[undone]
        )
    )
    parts.append(
        base[undone].assign(
            type="ITEM_UNDO",
            timestamp_ms=inside(again, _at(0.3, again)),
            before_id=item[undone],
            after_id=0,
        )
    )

    # Lo que consigue un equipo: se sortea por partida y tramo, a favor de quien va mejor.
    team = frames[(frames["participant_id"] == 1) & (frames["frame_index"] > 0)]
    advantage = players.loc[players["participant_id"] == 1].set_index("match_id")["_advantage"]
    blue_chance = 1 / (1 + np.exp(-0.8 * team["match_id"].map(advantage).to_numpy()))
    minute = team["frame_index"].to_numpy()

    def objective(happens: np.ndarray[Any, Any], **columns: str) -> pd.DataFrame:
        rows = team[happens]
        blue = rng.random(len(rows)) < blue_chance[happens]
        return rows[keys].assign(
            timestamp_ms=inside(rows, rng.random(len(rows))),
            team_id=np.where(blue, 100, 200),  # equipo que se beneficia
            killer_id=np.where(blue, 1, 6) + rng.integers(0, 5, len(rows)),
            **columns,
        )

    kills = [objective(rng.random(len(team)) < 0.6, type="CHAMPION_KILL") for _ in range(2)]
    for kill in kills:
        rival = np.where(kill["team_id"] == 100, 6, 1)
        kill["victim_id"] = rival + rng.integers(0, 5, len(kill))
        kill["assist_ids"] = [[] for _ in range(len(kill))]
        kill["team_id"] = pd.NA  # Riot no lo envía en las muertes
    parts.extend(kills)
    parts.append(
        objective(
            (minute >= 10) & (rng.random(len(team)) < 0.25),
            type="BUILDING_KILL",
            building_type="TOWER_BUILDING",
        )
    )
    parts.append(
        objective(
            (minute >= 6) & (minute % 5 == 1),
            type="ELITE_MONSTER_KILL",
            monster_type="DRAGON",
            monster_sub_type="FIRE_DRAGON",
        )
    )
    parts.append(
        objective(
            (minute >= 21) & (minute % 7 == 0),
            type="ELITE_MONSTER_KILL",
            monster_type="BARON_NASHOR",
        )
    )

    integers = ["participant_id", "killer_id", "victim_id", "item_id", "before_id", "after_id"]
    integers += ["level", "team_id"]
    parts = [p.astype({c: "Int64" for c in integers if c in p}) for p in parts]
    events = pd.concat(parts, ignore_index=True)
    events = events.sort_values(["match_id", "timestamp_ms"], kind="stable", ignore_index=True)
    events["event_index"] = events.groupby("match_id").cumcount()
    return events


def _at(fraction: float, rows: pd.DataFrame) -> np.ndarray[Any, Any]:
    return np.full(len(rows), fraction)


def _add_final_stats(
    players: pd.DataFrame, frames: pd.DataFrame, events: pd.DataFrame
) -> pd.DataFrame:
    """Totales del final de la partida, coherentes con el último frame y los eventos."""
    key = ["match_id", "participant_id"]
    final = frames.loc[frames["is_final"]].rename(
        columns={"level": "champ_level", "xp": "champ_experience", "total_gold": "gold_earned"}
    )
    columns = ["champ_level", "champ_experience", "gold_earned", "damage_to_champions"]
    columns += ["minions_killed", "jungle_minions_killed"]
    out = players.merge(final[key + columns], on=key, validate="one_to_one")

    kills = events[events["type"] == "CHAMPION_KILL"]
    index = pd.MultiIndex.from_frame(out[key])
    for name, column in (("kills", "killer_id"), ("deaths", "victim_id")):
        out[name] = kills.groupby(["match_id", column]).size().reindex(index, fill_value=0).array
    out["assists"] = 0

    # Las compras deshechas se repiten después: el inventario sale del oro final.
    owned = (out["gold_earned"] // ITEM_COST).clip(upper=6).to_numpy()
    for slot in range(7):
        bought = np.array(COMPLETED_ITEMS)[(out["participant_id"].to_numpy() + slot + 1) % 8]
        out[f"item{slot}"] = np.where((slot < owned) & (slot < 6), bought, 0)
    return out


def _static(patch_ids: tuple[int, ...]) -> tuple[pd.DataFrame, pd.DataFrame]:
    n_champions = len(ROLES) * CHAMPIONS_PER_ROLE
    champions = pd.DataFrame(
        [
            (patch, i, f"Synthetic{i}", f"Campeón sintético {i}", ["Synthetic"])
            for patch in patch_ids
            for i in range(1, n_champions + 1)
        ],
        columns=["patch_id", "champion_id", "champion_key", "name", "tags"],
    )
    items = pd.DataFrame(
        [
            (patch, item, f"Ítem sintético {item}", cost, True, recipe, [])
            for patch in patch_ids
            for item, cost, recipe in [
                (COMPONENT_ITEM, 400, []),
                *((i, ITEM_COST, [COMPONENT_ITEM]) for i in COMPLETED_ITEMS),
            ]
        ],
        columns=[
            *("patch_id", "item_id", "name", "gold_total", "on_summoners_rift"),
            *("builds_from", "builds_into"),
        ],
    )
    return champions, items
