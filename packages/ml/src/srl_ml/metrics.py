"""Métricas de probabilidades para un resultado binario (1 = victoria)."""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum


@dataclass(frozen=True, slots=True)
class CalibrationBin:
    """Un tramo de la curva de calibración: lo predicho frente a lo ocurrido."""

    lower: float  # incluido
    upper: float  # excluido, salvo en el último tramo (1.0)
    count: int
    mean_predicted: float
    observed_rate: float


def brier_score(y_true: Sequence[int], y_prob: Sequence[float]) -> float:
    """Error cuadrático medio de la probabilidad. 0 es perfecto; predecir siempre 0.5 da 0.25."""
    _check_inputs(y_true, y_prob)
    return fsum((p - y) ** 2 for y, p in zip(y_true, y_prob, strict=True)) / len(y_true)


def calibration_table(
    y_true: Sequence[int], y_prob: Sequence[float], *, n_bins: int = 10
) -> tuple[CalibrationBin, ...]:
    """Curva de calibración en `n_bins` tramos de igual ancho. Omite los tramos vacíos."""
    _check_inputs(y_true, y_prob)
    if n_bins < 1:
        raise ValueError("n_bins debe ser al menos 1")

    edges = [i / n_bins for i in range(n_bins + 1)]
    grouped: list[list[tuple[int, float]]] = [[] for _ in range(n_bins)]
    for y, p in zip(y_true, y_prob, strict=True):
        # Solo los cortes interiores: así p = 1.0 cae en el último tramo.
        grouped[bisect_right(edges, p, lo=1, hi=n_bins) - 1].append((y, p))

    return tuple(
        CalibrationBin(
            lower=edges[i],
            upper=edges[i + 1],
            count=len(rows),
            mean_predicted=fsum(p for _, p in rows) / len(rows),
            observed_rate=sum(y for y, _ in rows) / len(rows),
        )
        for i, rows in enumerate(grouped)
        if rows
    )


def expected_calibration_error(
    y_true: Sequence[int], y_prob: Sequence[float], *, n_bins: int = 10
) -> float:
    """Distancia media entre lo predicho y lo ocurrido, ponderada por filas. 0 es perfecto.

    Depende de `n_bins`: compara modelos siempre con el mismo valor.
    """
    table = calibration_table(y_true, y_prob, n_bins=n_bins)
    return fsum(b.count * abs(b.mean_predicted - b.observed_rate) for b in table) / len(y_true)


def _check_inputs(y_true: Sequence[int], y_prob: Sequence[float]) -> None:
    """Falla pronto: un NaN o una etiqueta rara daría una métrica falsa sin avisar."""
    if len(y_true) != len(y_prob):
        raise ValueError(f"longitudes distintas: {len(y_true)} y {len(y_prob)}")
    if len(y_true) == 0:
        raise ValueError("no hay filas que evaluar")
    if any(y not in (0, 1) for y in y_true):
        raise ValueError("y_true solo admite 0 y 1")
    # NaN también falla aquí: cualquier comparación con NaN es falsa.
    if not all(0.0 <= p <= 1.0 for p in y_prob):
        raise ValueError("y_prob debe estar entre 0 y 1")
