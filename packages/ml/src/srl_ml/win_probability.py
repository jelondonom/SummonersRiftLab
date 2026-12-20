"""Probabilidad de victoria del equipo azul en cada minuto. Solo para partidas terminadas.

Es la versión simple del modelo 5 de `PLAN.md`: una regresión logística. LightGBM entrará si la
mejora con datos reales.
"""

from dataclasses import dataclass

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from srl_ml.metrics import brier_score, expected_calibration_error

DIFFERENCES = (
    *("gold_diff", "xp_diff", "cs_diff", "kills_diff", "towers_diff"),
    *("inhibitors_diff", "dragons_diff", "elders_diff", "barons_diff"),
)
# Minutos en los que se evalúa: así cada partida cuenta una sola vez por corte.
CUTS = (5, 10, 15, 20, 25, 30)


@dataclass(frozen=True, slots=True)
class Evaluation:
    """Media de cada métrica en los cortes. `baseline_brier` es predecir la tasa base."""

    brier: float
    baseline_brier: float
    auc: float
    calibration_error: float

    @property
    def beats_baseline(self) -> bool:
        return self.brier < self.baseline_brier


@dataclass(frozen=True, slots=True)
class WinProbability:
    """Modelo entrenado y la tasa de victorias del azul en su entrenamiento."""

    pipeline: Pipeline
    base_rate: float

    def predict(self, minutes: pd.DataFrame) -> pd.Series:
        """Probabilidad de que gane el azul, una por fila de `match_minutes`."""
        values = self.pipeline.predict_proba(_inputs(minutes))[:, 1]
        return pd.Series(values, index=minutes.index, name="blue_probability", dtype="float64")


def fit(train: pd.DataFrame) -> WinProbability:
    """Entrena con filas de `match_minutes`. Cada partida pesa lo mismo, dure lo que dure."""
    if train["blue_win"].nunique() < 2:
        raise ValueError("el entrenamiento necesita victorias de los dos equipos")
    pipeline = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
    pipeline.fit(
        _inputs(train), train["blue_win"], logisticregression__sample_weight=train["weight"]
    )
    by_match = train.groupby("match_id")["blue_win"].first()
    return WinProbability(pipeline, float(by_match.mean()))


def evaluate(model: WinProbability, test: pd.DataFrame) -> Evaluation:
    """Mide el modelo en partidas posteriores a las de entrenamiento."""
    scores: list[tuple[float, float, float, float]] = []
    probability = model.predict(test)
    for cut in CUTS:
        at_cut = test["minute"] == cut
        won = test.loc[at_cut, "blue_win"].astype(int).tolist()
        if len(set(won)) < 2:  # sin los dos resultados el AUC no existe
            continue
        predicted = probability[at_cut].tolist()
        scores.append(
            (
                brier_score(won, predicted),
                brier_score(won, [model.base_rate] * len(won)),
                float(roc_auc_score(won, predicted)),
                expected_calibration_error(won, predicted),
            )
        )
    if not scores:
        raise ValueError("no hay ningún corte con victorias de los dos equipos")
    return Evaluation(*(sum(column) / len(scores) for column in zip(*scores, strict=True)))


def _inputs(minutes: pd.DataFrame) -> pd.DataFrame:
    """Diferencias hasta ese minuto. `weight` queda fuera: revela cuánto duró la partida."""
    inputs = minutes[list(DIFFERENCES)].astype("float64")
    # 1000 de oro al minuto 5 dicen más que al minuto 30.
    return inputs.assign(gold_diff_per_minute=inputs["gold_diff"] / minutes["minute"])
