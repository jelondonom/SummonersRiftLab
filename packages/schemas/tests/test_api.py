"""Contrato de la API: mínimos de muestra, campos prohibidos y formatos."""

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError
from srl_schemas import api

SEGMENT: dict[str, Any] = {"patch": "16.24", "role": "TOP"}
SAMPLE: dict[str, Any] = {"games": 100, "players": 30}


def _point(**changes: Any) -> dict[str, Any]:
    base = {"minute": 1, "games": 50, "p10": 1, "p25": 2, "p50": 3, "p75": 4, "p90": 5}
    return base | changes


def _curve(**changes: Any) -> dict[str, Any]:
    base = {
        "champion_id": 1,
        "segment": SEGMENT,
        "metric": "gold",
        "sample": SAMPLE,
        "points": [_point()],
        "baseline": [_point()],
    }
    return base | changes


def _spike(**changes: Any) -> dict[str, Any]:
    base = {
        "kind": "item",
        "ref_id": 3031,
        "label": "Ítem inventado",
        "median_minute": 14.5,
        "delta": 0.04,
        "ci_low": 0.01,
        "ci_high": 0.07,
        "sample": SAMPLE,
    }
    return base | changes


def test_curve_roundtrip_and_segment_defaults() -> None:
    curve = api.Curve.model_validate(_curve())

    assert curve.segment.tier is api.TierBand.ALL
    assert curve.segment.platform is api.PlatformFilter.ALL
    assert api.Curve.model_validate_json(curve.model_dump_json()) == curve


@pytest.mark.parametrize(
    ("model", "data"),
    [
        (api.Sample, {"games": 99, "players": 30}),
        (api.Sample, {"games": 100, "players": 29}),
        (api.CurvePoint, _point(games=49)),
        (api.CurvePoint, _point(minute=-1)),
        (api.Curve, _curve(points=[])),
        (api.Curve, _curve(baseline=[])),
        (api.Curve, _curve(metric="winrate")),
        (api.Segment, {"patch": "16", "role": "TOP"}),
        (api.Segment, {"patch": "16.24", "role": ""}),
        (api.Segment, {**SEGMENT, "tier": "gold"}),
        (api.Spike, _spike(delta=1.5)),
        (api.Spike, _spike(kind="rune")),
        (api.Release, {"patch": "16.24", "release_id": "X", "generated_at": "2026-12-20T10:00Z"}),
    ],
)
def test_rejects_bad_data(model: type[BaseModel], data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(data)


@pytest.mark.parametrize("field", ["puuid", "match_id", "player_key"])
def test_personal_fields_cannot_be_published(field: str) -> None:
    with pytest.raises(ValidationError):
        api.Curve.model_validate(_curve(**{field: "dato"}))


def test_no_model_declares_a_player_or_match() -> None:
    models = [
        value
        for value in vars(api).values()
        if isinstance(value, type) and issubclass(value, api.ApiModel)
    ]

    assert len(models) > 10
    for model in models:
        assert not {"puuid", "match_id", "player_key"} & set(model.model_fields)


def test_published_documents() -> None:
    champion = {"champion_id": 1, "key": "Annie", "name": "Annie", "roles": ["MIDDLE"]}
    detail = api.ChampionDetail.model_validate(
        {
            "patch": "16.24",
            "champion": champion,
            "segments": [{"segment": SEGMENT, "sample": SAMPLE}],
        }
    )
    listing = api.ChampionList(patch="16.24", champions=[detail.champion])
    spikes = api.SpikeList.model_validate(
        {"champion_id": 1, "segment": SEGMENT, "spikes": [_spike()]}
    )
    release = api.Release(
        patch="16.24",
        release_id="1624-20261220t1000",
        generated_at=datetime(2026, 12, 20, 10, tzinfo=UTC),
        games=200,
    )
    meta = api.Meta(latest_patch="16.24", releases=[release])
    error = api.ApiError(code=api.ErrorCode.NOT_READY, message="sin datos", request_id="r-1")

    assert listing.champions[0].roles == [api.Role.MIDDLE]
    assert spikes.spikes[0].ref_id == 3031
    assert (meta.min_games, meta.min_players) == (api.MIN_GAMES, api.MIN_PLAYERS)
    assert error.model_dump(mode="json")["code"] == "not_ready"


def test_models_are_frozen() -> None:
    sample = api.Sample(games=100, players=30)

    with pytest.raises(ValidationError):
        sample.games = 500
