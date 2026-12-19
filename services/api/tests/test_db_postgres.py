"""Integración con PostgreSQL real. Se salta sin `SRL_TEST_DATABASE_URL`."""

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, func, insert, make_url, select, text
from sqlalchemy.exc import IntegrityError, InternalError
from srl_api.config import Settings
from srl_api.db import models
from srl_api.db.migrate import alembic_config
from srl_api.db.session import build_engine
from srl_api.main import create_app

SERVER_URL = os.environ.get("SRL_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not SERVER_URL, reason="sin SRL_TEST_DATABASE_URL")

RELEASE = {
    "patch_id": 1624,
    "release_id": "1624-20261219t1030",
    "generated_at": datetime(2026, 12, 19, tzinfo=UTC),
    "games": 500,
}
CURVE = {
    "patch_id": 1624,
    "champion_id": 1,
    "role": "MIDDLE",
    "tier": "all",
    "platform": "all",
    "metric": "cs",
    "games": 100,
    "players": 30,
    "doc": {"points": []},
}


@pytest.fixture
def database_url() -> Iterator[str]:
    """Base temporal y vacía: nunca se toca una existente."""
    assert SERVER_URL is not None
    name = f"srl_test_{uuid.uuid4().hex[:12]}"
    server = create_engine(SERVER_URL, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield make_url(SERVER_URL).set(database=name).render_as_string(hide_password=False)
    finally:
        with server.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        server.dispose()


@pytest.fixture
def writer(database_url: str) -> Iterator[Engine]:
    """Base migrada y un motor con permiso de escritura."""
    command.upgrade(alembic_config(database_url), "head")
    engine = create_engine(database_url)
    yield engine
    engine.dispose()


def test_migration_matches_models_and_can_be_undone(database_url: str, writer: Engine) -> None:
    with writer.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), models.Base.metadata) == []

    command.downgrade(alembic_config(database_url), "base")
    with writer.connect() as connection:
        tables = connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ).scalars()
        assert set(tables) == {"alembic_version"}


@pytest.mark.parametrize("field", ["games", "players"])
def test_small_sample_is_rejected_by_the_database(writer: Engine, field: str) -> None:
    with writer.begin() as connection:
        connection.execute(insert(models.Release), RELEASE)
        connection.execute(insert(models.Curve), CURVE)
    with pytest.raises(IntegrityError, match="ck_curves_min_sample"), writer.begin() as connection:
        connection.execute(insert(models.Curve), {**CURVE, "metric": "gold", field: 29})


def test_deleting_a_release_deletes_its_data(writer: Engine) -> None:
    with writer.begin() as connection:
        connection.execute(insert(models.Release), RELEASE)
        connection.execute(insert(models.Curve), CURVE)
        connection.execute(models.Release.__table__.delete())
        assert connection.scalar(select(func.count()).select_from(models.Curve)) == 0


def test_ready_turns_ok_when_there_is_a_release(database_url: str, writer: Engine) -> None:
    app = create_app(Settings(database_url=SecretStr(database_url)))
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/ready").status_code == 503
        with writer.begin() as connection:
            connection.execute(insert(models.Release), RELEASE)
        response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_engine_cannot_write(database_url: str, writer: Engine) -> None:
    engine = build_engine(SecretStr(database_url))
    with pytest.raises(InternalError), engine.begin() as connection:
        connection.execute(insert(models.Release), RELEASE)
    engine.dispose()
