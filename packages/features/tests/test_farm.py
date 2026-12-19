"""Percentil de CS frente al mismo rol, tier, parche y minuto."""

import duckdb
import pandas as pd
import pytest
from srl_features.farm import farm_percentiles

COHORT = ["patch_id", "role", "tier", "minute"]


def test_percentile_definition(clean: duckdb.DuckDBPyConnection) -> None:
    table = farm_percentiles(clean, minutes=(10, 20))
    cohorts = table.groupby(COHORT)

    # (los que hicieron menos + la mitad de los empatados) / total
    ranks = cohorts["cs"].rank(method="average")
    size = cohorts["cs"].transform("size")
    expected = (ranks - 0.5) / size
    pd.testing.assert_series_equal(table["cs_percentile"], expected, check_names=False)
    assert (table["reference_rows"] == size).all()
    assert cohorts["cs_percentile"].mean().tolist() == pytest.approx([0.5] * cohorts.ngroups)


def test_excluded_rows(clean: duckdb.DuckDBPyConnection) -> None:
    table = farm_percentiles(clean)

    assert set(table["minute"]) == {10, 15, 20}
    assert set(table["role"]) == {"TOP", "JUNGLE", "MIDDLE", "BOTTOM"}
    assert table["tier"].notna().all()


def test_everyone_tied(scratch: duckdb.DuckDBPyConnection) -> None:
    scratch.execute("UPDATE clean.frames SET cs = 50")
    assert (farm_percentiles(scratch)["cs_percentile"] == 0.5).all()
