"""Migración sin base de datos: el SQL generado y el punto de entrada."""

import io

import pytest
from alembic import command
from srl_api.db import migrate, models

URL = "postgresql+psycopg://usuario:clave-falsa@127.0.0.1:1/srl"


def test_offline_sql_has_tables_and_constraints() -> None:
    config = migrate.alembic_config(URL)
    config.output_buffer = io.StringIO()
    command.upgrade(config, "head", sql=True)
    sql = config.output_buffer.getvalue()

    for table in models.Base.metadata.tables:
        assert f"CREATE TABLE {table} " in sql
    assert f"games >= {models.MIN_GAMES} AND players >= {models.MIN_PLAYERS}" in sql
    assert sql.count("ON DELETE CASCADE") == 3
    assert "puuid" not in sql and "match_id" not in sql and "player_key" not in sql


def test_minimums_match_the_shared_contract() -> None:
    """Se activa solo cuando exista `srl_schemas.api` (W3-03)."""
    contract = pytest.importorskip("srl_schemas.api")
    assert (contract.MIN_GAMES, contract.MIN_PLAYERS) == (models.MIN_GAMES, models.MIN_PLAYERS)


def test_migrate_needs_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        migrate.main()


def test_migrate_upgrades_to_head(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[object, str]] = []
    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.setattr(command, "upgrade", lambda config, rev: calls.append((config, rev)))
    migrate.main()
    [(config, revision)] = calls
    assert revision == "head"
    assert config.attributes["database_url"] == URL  # type: ignore[attr-defined]
