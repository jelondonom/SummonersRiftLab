"""Lo personal no llega a disco y redactar no rompe la lectura (CT-08, CT-09)."""

import gzip
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from typing import Any, get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, JsonValue
from srl_schemas.raw import REDACTED_KEYS, RawKind, redact

# Copiado a mano del ADR 0002 §3: quitar una clave de la lista del código debe fallar aquí
MUST_BE_REDACTED = {
    "gameName",
    "tagLine",
    "riotIdGameName",
    "riotIdName",
    "riotIdTagline",
    "summonerId",
    "summonerName",
    "summonerLevel",
    "profileIcon",
    "PlayerBehavior",
    "causedGameEndFromIGNBSurrender",
    "wasPremadeWithIGNBGameEndCauser",
    "wasPremadeWithSevereTransgressor",
    "wasSevereTransgressor",
}
CANARY = "Nombre-Canario"


@pytest.mark.parametrize("kind", list(RawKind))
def test_nothing_personal_reaches_disk(
    kind: RawKind, payload: Callable[[RawKind], Any], deliver: Callable[..., Path]
) -> None:
    body = payload(kind)
    target = body[0] if isinstance(body, list) else body
    target.update(dict.fromkeys(MUST_BE_REDACTED, CANARY))
    target["anidado"] = [{key: CANARY for key in MUST_BE_REDACTED}]

    text = gzip.decompress(deliver(kind, body).read_bytes()).decode()

    assert CANARY not in text
    assert not [key for key in MUST_BE_REDACTED if f'"{key}"' in text]


def _objects(leaf_keys: st.SearchStrategy[str]) -> st.SearchStrategy[JsonValue]:
    """JSON anidado arbitrario cuyas claves salen de `leaf_keys`."""
    return st.recursive(
        st.none() | st.booleans() | st.integers() | st.text(max_size=5),
        lambda child: st.lists(child, max_size=3) | st.dictionaries(leaf_keys, child, max_size=3),
        max_leaves=15,
    )


def _keys(value: JsonValue) -> set[str]:
    if isinstance(value, dict):
        return set(value).union(*(_keys(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(_keys(item) for item in value))
    return set()


@given(_objects(st.sampled_from([*sorted(MUST_BE_REDACTED), "puuid", "kills"])))
def test_redact_removes_every_listed_key(body: JsonValue) -> None:  # CT-08
    original = deepcopy(body)

    clean = redact(body)

    assert not _keys(clean) & MUST_BE_REDACTED
    assert redact(clean) == clean
    assert body == original  # no muta la entrada


@given(_objects(st.text(max_size=8).filter(lambda key: key not in REDACTED_KEYS)))
def test_redact_keeps_everything_else(body: JsonValue) -> None:  # CT-08
    assert redact(body) == body


def _aliases(annotation: Any, seen: set[type[BaseModel]]) -> set[str]:
    """Nombres de Riot de un modelo y de todo lo que contiene."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation in seen:
            return set()
        seen.add(annotation)
        found: set[str] = set()
        for name, info in annotation.model_fields.items():
            found |= {info.alias or name} | _aliases(info.annotation, seen)
        return found
    return set().union(*(_aliases(arg, seen) for arg in get_args(annotation)))


@pytest.mark.parametrize("kind", list(RawKind))
def test_redaction_never_removes_a_modelled_field(  # CT-09
    kind: RawKind, models: dict[RawKind, type[BaseModel]]
) -> None:
    # Solo lo que se guarda en disco: `Account` tiene gameName y tagLine, pero no se guarda
    record = models[kind]
    aliases = _aliases(record.model_fields["payload"].annotation, set())

    # La recorrida llega hasta los jugadores (el timeline no los identifica por puuid)
    assert aliases & {"puuid", "participantId"}
    assert not aliases & REDACTED_KEYS
