"""Split temporal: entrena con el pasado y evalúa con el futuro. Nunca aleatorio."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol


class Orderable(Protocol):
    """Clave que se puede ordenar con `<`. También debe ser hashable."""

    def __lt__(self, other: Any, /) -> bool: ...


@dataclass(frozen=True, slots=True)
class TemporalSplit[K]:
    """Posiciones de las filas de cada parte y las claves que contiene."""

    train: tuple[int, ...]
    valid: tuple[int, ...]
    test: tuple[int, ...]
    train_keys: tuple[K, ...]
    valid_keys: tuple[K, ...]
    test_keys: tuple[K, ...]


def temporal_split[K: Orderable](
    keys: Sequence[K], *, n_valid: int = 1, n_test: int = 1
) -> TemporalSplit[K]:
    """Reparte las filas según su clave temporal (el parche).

    `keys` lleva una clave por fila, en cualquier orden. Las últimas `n_test` claves
    distintas van a test, las `n_valid` anteriores a validación y el resto a train.
    Una clave nunca se divide: todas las filas de un parche, y por tanto de una
    partida, quedan en la misma parte.

    Las claves deben ordenarse en el tiempo. El texto no sirve para parches, porque
    "16.10" < "16.9": usa una tupla como (16, 10).

    ValueError si no hay claves suficientes para dejar al menos una en train.
    """
    if n_valid < 0:
        raise ValueError("n_valid no puede ser negativo")
    if n_test < 1:
        raise ValueError("n_test debe ser al menos 1")

    ordered = sorted(set(keys))
    n_train = len(ordered) - n_valid - n_test
    if n_train < 1:
        raise ValueError(
            f"hacen falta al menos {n_valid + n_test + 1} claves distintas, hay {len(ordered)}"
        )

    train_keys = tuple(ordered[:n_train])
    valid_keys = tuple(ordered[n_train : n_train + n_valid])
    test_keys = tuple(ordered[n_train + n_valid :])

    def rows_in(part: tuple[K, ...]) -> tuple[int, ...]:
        wanted = set(part)
        return tuple(row for row, key in enumerate(keys) if key in wanted)

    return TemporalSplit(
        train=rows_in(train_keys),
        valid=rows_in(valid_keys),
        test=rows_in(test_keys),
        train_keys=train_keys,
        valid_keys=valid_keys,
        test_keys=test_keys,
    )
