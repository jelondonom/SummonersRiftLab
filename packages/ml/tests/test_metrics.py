"""Brier y calibración contra valores calculados a mano y propiedades generales."""

from collections.abc import Callable, Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st
from srl_ml.metrics import brier_score, calibration_table, expected_calibration_error

Metric = Callable[[Sequence[int], Sequence[float]], object]
METRICS: list[Metric] = [brier_score, calibration_table, expected_calibration_error]

rows = st.lists(st.tuples(st.integers(0, 1), st.floats(0, 1)), min_size=1, max_size=80)


def test_brier_by_hand() -> None:
    # (0.2² + 0.4² + 0.1²) / 3
    assert brier_score([1, 0, 1], [0.8, 0.4, 0.9]) == pytest.approx(0.07)


def test_brier_reference_values() -> None:
    assert brier_score([1, 0], [1.0, 0.0]) == 0.0
    assert brier_score([1, 0], [0.0, 1.0]) == 1.0
    assert brier_score([True, False], [0.5, 0.5]) == 0.25


def test_calibration_table_by_hand() -> None:
    table = calibration_table([0, 1, 1, 1], [0.1, 0.3, 0.8, 1.0], n_bins=2)

    assert [(b.lower, b.upper, b.count) for b in table] == [(0.0, 0.5, 2), (0.5, 1.0, 2)]
    assert [b.mean_predicted for b in table] == pytest.approx([0.2, 0.9])
    assert [b.observed_rate for b in table] == [0.5, 1.0]


def test_bin_edges() -> None:
    # 0.58 * 100 = 57.99… en coma flotante: el corte debe seguir incluido en su tramo.
    (only,) = calibration_table([1], [0.58], n_bins=100)
    assert only.lower == 0.58

    first, last = calibration_table([0, 1], [0.0, 1.0])
    assert (first.lower, last.upper) == (0.0, 1.0)


def test_ece_by_hand() -> None:
    # Tramos de la prueba anterior: (2 * 0.3 + 2 * 0.1) / 4
    ece = expected_calibration_error([0, 1, 1, 1], [0.1, 0.3, 0.8, 1.0], n_bins=2)
    assert ece == pytest.approx(0.2)


def test_calibrated_but_useless_model() -> None:
    """Calibrar no basta: predecir siempre la tasa base da ECE 0 y un Brier de 0.25."""
    y_true, y_prob = [0, 1, 0, 1], [0.5] * 4
    assert expected_calibration_error(y_true, y_prob) == 0.0
    assert brier_score(y_true, y_prob) == 0.25


@given(rows)
def test_properties(data: list[tuple[int, float]]) -> None:
    y_true = [y for y, _ in data]
    y_prob = [p for _, p in data]
    table = calibration_table(y_true, y_prob)

    assert sum(b.count for b in table) == len(data)
    assert sum(b.count * b.observed_rate for b in table) == pytest.approx(sum(y_true))
    for b in table:
        assert b.lower - 1e-12 <= b.mean_predicted <= b.upper + 1e-12
    assert 0.0 <= brier_score(y_true, y_prob) <= 1.0
    assert 0.0 <= expected_calibration_error(y_true, y_prob) <= 1.0


@pytest.mark.parametrize("metric", METRICS)
@pytest.mark.parametrize(
    ("y_true", "y_prob", "message"),
    [
        ([1], [0.5, 0.5], "longitudes"),
        ([], [], "no hay filas"),
        ([2], [0.5], "y_true"),
        ([1], [1.1], "y_prob"),
        ([1], [-0.1], "y_prob"),
        ([1], [float("nan")], "y_prob"),
    ],
)
def test_bad_inputs(metric: Metric, y_true: list[int], y_prob: list[float], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        metric(y_true, y_prob)


def test_bad_bins() -> None:
    with pytest.raises(ValueError, match="n_bins"):
        calibration_table([1], [0.5], n_bins=0)
