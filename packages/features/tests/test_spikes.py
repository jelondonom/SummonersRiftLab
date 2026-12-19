"""Cuándo se completa un ítem o se llega a un nivel clave."""

import duckdb
import pytest
from srl_features.spikes import spike_events
from srl_features.synthetic import COMPLETED_ITEMS, COMPONENT_ITEM

ITEM, OTHER = COMPLETED_ITEMS[:2]


def _item_times(
    con: duckdb.DuckDBPyConnection, events: list[tuple[int, str, int]]
) -> dict[int, int]:
    """Deja solo estas compras, del participante 1 de una partida: (ms, tipo, ítem)."""
    row = con.execute("SELECT platform, patch_id, match_id FROM clean.matches LIMIT 1").fetchone()
    assert row is not None
    con.execute("DELETE FROM clean.events")
    con.executemany(
        "INSERT INTO clean.events BY NAME SELECT $1 AS platform, $2 AS patch_id, $3 AS match_id, "
        "$4 AS event_index, $5 AS timestamp_ms, $6 AS type, 1 AS participant_id, "
        "if($6 = 'ITEM_UNDO', NULL, $7) AS item_id, if($6 = 'ITEM_UNDO', $7, NULL) AS before_id",
        [(*row, i, *event) for i, event in enumerate(events)],
    )
    table = spike_events(con)
    return dict(zip(table["ref_id"].tolist(), table["timestamp_ms"].tolist(), strict=True))


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ([(70_000, "ITEM_PURCHASED", ITEM)], {ITEM: 70_000}),
        # Deshacer borra la compra.
        ([(70_000, "ITEM_PURCHASED", ITEM), (71_000, "ITEM_UNDO", ITEM)], {}),
        # Si la repite, cuenta la segunda.
        (
            [
                (70_000, "ITEM_PURCHASED", ITEM),
                (71_000, "ITEM_UNDO", ITEM),
                (90_000, "ITEM_PURCHASED", ITEM),
            ],
            {ITEM: 90_000},
        ),
        # Deshacer la segunda copia no borra la primera.
        (
            [
                (70_000, "ITEM_PURCHASED", ITEM),
                (90_000, "ITEM_PURCHASED", ITEM),
                (91_000, "ITEM_UNDO", ITEM),
            ],
            {ITEM: 70_000},
        ),
        # Deshacer un ítem no afecta a otro, ni falla si no hubo compra.
        ([(70_000, "ITEM_PURCHASED", ITEM), (71_000, "ITEM_UNDO", OTHER)], {ITEM: 70_000}),
        # Los componentes no cuentan.
        ([(70_000, "ITEM_PURCHASED", COMPONENT_ITEM)], {}),
    ],
)
def test_items(
    scratch: duckdb.DuckDBPyConnection,
    events: list[tuple[int, str, int]],
    expected: dict[int, int],
) -> None:
    assert _item_times(scratch, events) == expected


def test_minute_before_is_in_the_past(clean: duckdb.DuckDBPyConnection) -> None:
    table = spike_events(clean)
    clean.register("spikes", table)
    late = clean.execute(
        "SELECT count(*) FROM spikes s JOIN clean.frames f USING (match_id, participant_id) "
        "WHERE f.frame_index = s.minute_before AND f.timestamp_ms >= s.timestamp_ms"
    ).fetchall()
    clean.unregister("spikes")

    assert late == [(0,)]
    assert set(table["kind"]) == {"item", "level"}
    assert set(table.loc[table["kind"] == "level", "ref_id"]) <= {6, 11, 16}


def test_level_six_matches_frames(clean: duckdb.DuckDBPyConnection) -> None:
    """El frame anterior al nivel 6 aún no lo tiene."""
    table = spike_events(clean)
    six = table[(table["kind"] == "level") & (table["ref_id"] == 6)]
    frames = clean.execute(
        "SELECT match_id, participant_id, frame_index AS minute_before, level FROM clean.frames"
    ).df()
    joined = six.merge(frames, on=["match_id", "participant_id", "minute_before"])
    assert len(joined) == len(six) > 0
    assert (joined["level"] < 6).all()
