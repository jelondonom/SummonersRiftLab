"""El modelo aprende de parches pasados y se mide en uno posterior."""

import duckdb
import pandas as pd
import pytest
from srl_features.match_minutes import match_minutes
from srl_ml.win_probability import evaluate, fit


@pytest.fixture(scope="module")
def minutes(clean: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return match_minutes(clean)


def test_beats_baseline_on_a_later_patch(minutes: pd.DataFrame) -> None:
    model = fit(minutes[minutes["patch_id"] < 1624])
    result = evaluate(model, minutes[minutes["patch_id"] == 1624])

    assert result.beats_baseline
    assert result.auc > 0.65
    assert 0 <= result.calibration_error < 0.15


def test_weight_is_not_an_input(minutes: pd.DataFrame) -> None:
    """`weight` revela la duración: cambiarlo al predecir no puede cambiar nada."""
    model = fit(minutes)
    pd.testing.assert_series_equal(
        model.predict(minutes), model.predict(minutes.assign(weight=0.5))
    )


def test_needs_both_results(minutes: pd.DataFrame) -> None:
    only_blue = minutes[minutes["blue_win"]]
    with pytest.raises(ValueError, match="dos equipos"):
        fit(only_blue)
    with pytest.raises(ValueError, match="dos equipos"):
        evaluate(fit(minutes), only_blue)
