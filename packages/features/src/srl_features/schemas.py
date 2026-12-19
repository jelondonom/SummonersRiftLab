"""Esquemas pandera de las tablas de `features/`. El diccionario está en `FEATURES.md`.

Son los que pide `srl_data.store.write_features` (ADR 0003 §8). `strict=True` impide que se cuele
una columna sin documentar, como `player_key`. `coerce=True` fija los tipos también cuando la tabla
sale vacía, donde pandas no puede deducirlos.
"""

import pandera.pandas as pa

METRICS = ("gold", "cs", "xp", "damage")
TIER_BANDS = ("emerald", "diamond", "master_plus")
PLATFORMS = ("la1", "la2")


def _patch_id() -> pa.Column:
    return pa.Column("int64", pa.Check.ge(100))


CURVES = pa.DataFrameSchema(
    {
        "patch_id": _patch_id(),
        "platform": pa.Column(str, pa.Check.isin(["all", *PLATFORMS])),
        "tier": pa.Column(str, pa.Check.isin(["all", *TIER_BANDS])),
        "role": pa.Column(str),
        "champion_id": pa.Column("Int32", nullable=True),  # nulo: todos los campeones del rol
        "metric": pa.Column(str, pa.Check.isin(METRICS)),
        "minute": pa.Column("int16", pa.Check.ge(0)),
        "games": pa.Column("int64", pa.Check.ge(1)),
        "segment_games": pa.Column("int64", pa.Check.ge(1)),
        "segment_players": pa.Column("int64", pa.Check.ge(1)),
        "p10": pa.Column("float64", pa.Check.ge(0)),
        "p25": pa.Column("float64"),
        "p50": pa.Column("float64"),
        "p75": pa.Column("float64"),
        "p90": pa.Column("float64"),
    },
    checks=pa.Check(
        lambda d: (
            (d["p10"] <= d["p25"])
            & (d["p25"] <= d["p50"])
            & (d["p50"] <= d["p75"])
            & (d["p75"] <= d["p90"])
        ),
        error="los cuantiles deben ir en orden",
    ),
    unique=["patch_id", "platform", "tier", "role", "champion_id", "metric", "minute"],
    strict=True,
    coerce=True,
)

FARM = pa.DataFrameSchema(
    {
        "platform": pa.Column(str, pa.Check.isin(PLATFORMS)),
        "patch_id": _patch_id(),
        "match_id": pa.Column(str),
        "participant_id": pa.Column("int8", pa.Check.in_range(1, 10)),
        "minute": pa.Column("int16", pa.Check.ge(1)),
        "champion_id": pa.Column("int32"),
        "role": pa.Column(str, pa.Check.ne("UTILITY")),
        "tier": pa.Column(str, pa.Check.isin(TIER_BANDS)),
        "cs": pa.Column("int16", pa.Check.ge(0)),
        "cs_percentile": pa.Column("float64", pa.Check.in_range(0, 1)),
        "reference_rows": pa.Column("int64", pa.Check.ge(1)),
    },
    unique=["match_id", "participant_id", "minute"],
    strict=True,
    coerce=True,
)

MATCH_MINUTES = pa.DataFrameSchema(
    {
        "platform": pa.Column(str, pa.Check.isin(PLATFORMS)),
        "patch_id": _patch_id(),
        "match_id": pa.Column(str),
        "minute": pa.Column("int16", pa.Check.ge(1)),
        "gold_diff": pa.Column("int64"),
        "xp_diff": pa.Column("int64"),
        "cs_diff": pa.Column("int64"),
        "kills_diff": pa.Column("int64"),
        "towers_diff": pa.Column("int64"),
        "inhibitors_diff": pa.Column("int64"),
        "dragons_diff": pa.Column("int64"),
        "elders_diff": pa.Column("int64"),
        "barons_diff": pa.Column("int64"),
        "blue_win": pa.Column(bool),
        "weight": pa.Column("float64", pa.Check.in_range(0, 1, include_min=False)),
    },
    unique=["match_id", "minute"],
    strict=True,
    coerce=True,
)

SPIKE_EVENTS = pa.DataFrameSchema(
    {
        "platform": pa.Column(str, pa.Check.isin(PLATFORMS)),
        "patch_id": _patch_id(),
        "match_id": pa.Column(str),
        "participant_id": pa.Column("int8", pa.Check.in_range(1, 10)),
        "kind": pa.Column(str, pa.Check.isin(["item", "level"])),
        "ref_id": pa.Column("int32", pa.Check.ge(1)),
        "timestamp_ms": pa.Column("int32", pa.Check.ge(0)),
        "minute_before": pa.Column("int16", pa.Check.ge(0)),
    },
    unique=["match_id", "participant_id", "kind", "ref_id"],
    strict=True,
    coerce=True,
)
