"""Los notebooks del repo se ejecutan de principio a fin y se guardan sin salidas."""

import json
import runpy
from pathlib import Path

import matplotlib
import pytest

NOTEBOOKS = sorted((Path(__file__).parents[3] / "notebooks").glob("*.ipynb"))


def _cells(path: Path) -> list[dict[str, object]]:
    cells: list[dict[str, object]] = json.loads(path.read_text(encoding="utf-8"))["cells"]
    return [c for c in cells if c["cell_type"] == "code"]


def test_there_are_notebooks() -> None:
    assert NOTEBOOKS


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.stem)
def test_saved_without_outputs(path: Path) -> None:
    """Las salidas podrían llevar filas de partidas reales a un repo público."""
    assert all(not cell["outputs"] and cell["execution_count"] is None for cell in _cells(path))


# plt.show() sin pantalla avisa en cada gráfica.
@pytest.mark.filterwarnings("ignore:FigureCanvasAgg is non-interactive")
@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.stem)
def test_runs(path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    matplotlib.use("Agg")
    monkeypatch.setenv("SRL_DATA_DIR", str(tmp_path))
    monkeypatch.chdir(path.parent)
    script = tmp_path / f"{path.stem}.py"
    script.write_text(
        "\n\n".join("".join(cell["source"]) for cell in _cells(path)),  # type: ignore[arg-type]
        encoding="utf-8",
    )
    runpy.run_path(str(script))
    assert list((tmp_path / "reports").glob("*.xlsx"))
