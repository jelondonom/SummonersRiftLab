"""El split respeta el tiempo, no parte claves y no pierde filas."""

from itertools import pairwise
from typing import NamedTuple

import pytest
from hypothesis import given
from hypothesis import strategies as st
from srl_ml.split import temporal_split


class FakePatch(NamedTuple):
    """Doble de la clave real: se ordena como números."""

    major: int
    minor: int


def test_last_patches_go_to_test() -> None:
    keys = [FakePatch(16, 10), FakePatch(16, 8), FakePatch(16, 9), FakePatch(16, 8)]

    split = temporal_split(keys)

    # 16.10 es posterior a 16.9 aunque como texto vaya antes.
    assert split.train_keys == (FakePatch(16, 8),)
    assert split.valid_keys == (FakePatch(16, 9),)
    assert split.test_keys == (FakePatch(16, 10),)
    assert (split.train, split.valid, split.test) == ((1, 3), (2,), (0,))


def test_custom_sizes() -> None:
    split = temporal_split([1, 2, 3, 4, 5], n_valid=0, n_test=2)

    assert split.train_keys == (1, 2, 3)
    assert split.valid == ()
    assert split.test_keys == (4, 5)


@pytest.mark.parametrize("keys", [[], [1], [1, 2, 2, 1]])
def test_too_few_keys(keys: list[int]) -> None:
    with pytest.raises(ValueError, match="al menos 3 claves"):
        temporal_split(keys)


@pytest.mark.parametrize(("n_valid", "n_test"), [(-1, 1), (1, 0), (0, -1)])
def test_invalid_sizes(n_valid: int, n_test: int) -> None:
    with pytest.raises(ValueError, match=r"n_valid|n_test"):
        temporal_split([1, 2, 3, 4], n_valid=n_valid, n_test=n_test)


patches = st.tuples(st.integers(14, 17), st.integers(1, 24))


@given(
    keys=st.lists(patches, min_size=5, max_size=60).filter(lambda k: len(set(k)) >= 5),
    n_valid=st.integers(0, 2),
    n_test=st.integers(1, 2),
)
def test_no_leakage(keys: list[tuple[int, int]], n_valid: int, n_test: int) -> None:
    split = temporal_split(keys, n_valid=n_valid, n_test=n_test)

    # Cada fila aparece una sola vez.
    assert sorted(split.train + split.valid + split.test) == list(range(len(keys)))
    # Todo el pasado es estrictamente anterior a todo el futuro.
    parts = [[keys[i] for i in part] for part in (split.train, split.valid, split.test) if part]
    for past, future in pairwise(parts):
        assert max(past) < min(future)
    # Las claves declaradas son las de las filas.
    assert {keys[i] for i in split.test} == set(split.test_keys)
    assert len(split.test_keys) == n_test
    assert len(split.valid_keys) == n_valid
