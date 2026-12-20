"""Datos sintéticos compartidos, con partidas de sobra para llegar a la muestra mínima."""

import duckdb
import pytest
from srl_features.synthetic import synthetic_clean


@pytest.fixture(scope="session")
def clean() -> duckdb.DuckDBPyConnection:
    """Tres parches. De solo lectura: ningún test la modifica."""
    return synthetic_clean(1100, seed=5)
