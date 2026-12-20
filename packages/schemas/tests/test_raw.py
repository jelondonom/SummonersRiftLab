"""Sobre crudo: redacción, rutas, ida y vuelta y entradas corruptas."""

import gzip
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, JsonValue, ValidationError
from srl_schemas.league import ApexLeague, LeagueEntry
from srl_schemas.match import Match
from srl_schemas.platform import Platform
from srl_schemas.raw import (
    REDACTED_KEYS,
    RawKind,
    RawRecord,
    dump_raw,
    load_raw,
    raw_path,
    redact,
)
from srl_schemas.timeline import Timeline

FETCHED_AT = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)

# Modelo y fixture de cada tipo. Un RawKind nuevo sin entrada aquí rompe el test.
CASES: dict[RawKind, tuple[type[BaseModel], str]] = {
    RawKind.LEAGUE_ENTRIES: (RawRecord[list[LeagueEntry]], "league_entries_payload"),
    RawKind.LEAGUE_APEX: (RawRecord[ApexLeague], "apex_payload"),
    RawKind.MATCH: (RawRecord[Match], "match_payload"),
    RawKind.TIMELINE: (RawRecord[Timeline], "timeline_payload"),
}


def _record(kind: RawKind, payload: JsonValue) -> RawRecord[JsonValue]:
    return RawRecord[JsonValue](
        kind=kind, platform=Platform.LAN, key="LA1_1", fetched_at=FETCHED_AT, payload=payload
    )


def _keys(value: JsonValue) -> set[str]:
    if isinstance(value, dict):
        return set(value).union(*(_keys(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(_keys(item) for item in value))
    return set()


@pytest.mark.parametrize("key", sorted(REDACTED_KEYS))
def test_redact_each_key_at_depth(key: str) -> None:
    payload: JsonValue = {"a": [{"b": {key: "secreto", "queda": 1}}], key: "secreto"}

    assert redact(payload) == {"a": [{"b": {"queda": 1}}]}


json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(max_size=5),
    lambda children: (
        st.lists(children, max_size=4)
        | st.dictionaries(st.sampled_from([*sorted(REDACTED_KEYS), "a", "b"]), children, max_size=4)
    ),
    max_leaves=20,
)


@given(json_values)
def test_redact_properties(payload: JsonValue) -> None:
    original = deepcopy(payload)
    clean = redact(payload)

    assert payload == original  # no muta la entrada
    assert not _keys(clean) & REDACTED_KEYS
    assert redact(clean) == clean


@pytest.mark.parametrize("kind", list(RawKind))
def test_redacted_roundtrip_every_kind(kind: RawKind, request: pytest.FixtureRequest) -> None:
    record_type, fixture = CASES[kind]
    payload = redact(request.getfixturevalue(fixture))

    blob = dump_raw(_record(kind, payload))
    loaded: Any = load_raw(blob, record_type)
    untyped = load_raw(blob, RawRecord[JsonValue])

    assert loaded.kind is kind
    assert loaded.fetched_at == FETCHED_AT
    assert untyped.payload == payload  # el crudo conserva lo que no modelamos


def test_redaction_removes_names_from_match(match_payload: dict[str, Any]) -> None:
    blob = dump_raw(_record(RawKind.MATCH, redact(match_payload)))

    assert b"Nombre Inventado" not in gzip.decompress(blob)


def test_empty_league_page_is_valid() -> None:
    blob = dump_raw(_record(RawKind.LEAGUE_ENTRIES, []))

    assert load_raw(blob, RawRecord[list[LeagueEntry]]).payload == []


def test_dump_is_deterministic(apex_payload: dict[str, Any]) -> None:
    record = _record(RawKind.LEAGUE_APEX, apex_payload)

    assert dump_raw(record) == dump_raw(record)


@pytest.mark.parametrize(
    "blob",
    [
        b"",
        b"esto no es gzip",
        gzip.compress(b'{"version": 1}')[:-6],  # truncado
        gzip.compress(b"x")[:10] + b"\xff\xff\xff",  # cabecera buena, deflate roto
        gzip.compress(b"no es json"),
    ],
)
def test_load_corrupt_blob(blob: bytes) -> None:
    with pytest.raises(ValueError):
        load_raw(blob, RawRecord[JsonValue])


@pytest.mark.parametrize(
    "change",
    [{"version": 2}, {"fetched_at": "2026-12-19T12:00:00"}, {"platform": "na1"}],
)
def test_load_rejects_bad_envelope(change: dict[str, Any]) -> None:
    envelope = _record(RawKind.MATCH, {}).model_dump(mode="json") | change

    with pytest.raises(ValidationError):
        RawRecord[JsonValue].model_validate(envelope)


@pytest.mark.parametrize("record_type", [RawRecord[Match], RawRecord[list[LeagueEntry]]])
def test_load_error_hides_input(record_type: type[BaseModel]) -> None:
    payload: JsonValue = [{"puuid": ["puuid-canario"]}]

    with pytest.raises(ValidationError) as raised:
        load_raw(dump_raw(_record(RawKind.MATCH, payload)), record_type)

    assert "puuid-canario" not in str(raised.value)


def test_raw_path(tmp_path: Path) -> None:
    path = raw_path(tmp_path, RawKind.TIMELINE, Platform.LAS, "LA2_123")

    assert path == tmp_path / "timeline" / "la2" / "LA2_123.json.gz"


@pytest.mark.parametrize(
    "key", ["", "..", "../x", "a/b", "a\\b", "a b", "a.b", "LA1_1\n", "ñ", "C:x"]
)
def test_raw_path_rejects(tmp_path: Path, key: str) -> None:
    with pytest.raises(ValueError, match="clave"):
        raw_path(tmp_path, RawKind.MATCH, Platform.LAN, key)


@pytest.mark.parametrize(
    ("kind", "fixture"),
    [(RawKind.LEAGUE_ENTRIES, "league_entries_payload"), (RawKind.LEAGUE_APEX, "apex_payload")],
)
def test_league_results_never_reach_disk(
    kind: RawKind, fixture: str, request: pytest.FixtureRequest
) -> None:
    payload = redact(request.getfixturevalue(fixture))

    text = gzip.decompress(dump_raw(_record(kind, payload)))

    for key in (b"leaguePoints", b"wins", b"losses"):
        assert key not in text


def test_redacted_keys_do_not_break_models() -> None:
    aliases = {
        field.alias
        for model in (Match, Timeline, LeagueEntry, ApexLeague)
        for field in model.model_fields.values()
    }

    assert not aliases & REDACTED_KEYS


def test_fetched_at_is_normalized_to_utc() -> None:
    envelope = _record(RawKind.MATCH, {}).model_dump(mode="json")
    envelope["fetched_at"] = "2026-12-19T07:00:00-05:00"

    record = RawRecord[JsonValue].model_validate(envelope)

    assert record.fetched_at.tzinfo is UTC
    assert record.fetched_at == FETCHED_AT


def test_repr_hides_payload() -> None:
    record = _record(RawKind.MATCH, {"puuid": "puuid-canario"})

    assert "puuid-canario" not in repr(record)
    assert "puuid-canario" not in str(record)
