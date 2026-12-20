"""Fixtures comunes: app, logs, base temporal y publicaciones sintéticas."""

import io
import json
import logging
import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from srl_api.config import Settings
from srl_api.db.migrate import alembic_config
from srl_api.logs import JsonFormatter
from srl_api.main import create_app
from srl_schemas.api import (
    Champion,
    ChampionDetail,
    Curve,
    CurvePoint,
    Metric,
    Release,
    Role,
    Sample,
    Segment,
    SegmentInfo,
    Spike,
    SpikeList,
)

WEB = "https://web.example.com"
SERVER_URL = os.environ.get("SRL_TEST_DATABASE_URL")


@pytest.fixture
def app() -> FastAPI:
    """App de producción, independiente de las variables de entorno de la máquina."""
    return create_app(Settings(cors_origins=(WEB,)))


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app, base_url="http://localhost")


@pytest.fixture
def read_logs(app: FastAPI) -> Iterator[Callable[[], list[dict[str, object]]]]:
    """Devuelve las líneas JSON emitidas por `srl_api` durante el test."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("srl_api")
    logger.addHandler(handler)
    yield lambda: [json.loads(line) for line in stream.getvalue().splitlines()]
    logger.removeHandler(handler)


@pytest.fixture
def database_url() -> Iterator[str]:
    """Base temporal y vacía: nunca se toca una existente."""
    if not SERVER_URL:
        pytest.skip("sin SRL_TEST_DATABASE_URL")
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


def _publication(
    folder: Path, patch: str, release_id: str, names: tuple[str, ...], generated_at: str
) -> Path:
    """Publicación sintética: un campeón por nombre, con una curva de CS y sus spikes en MIDDLE."""
    segment = Segment(patch=patch, role=Role.MIDDLE)
    sample = Sample(games=120, players=40)
    points = [
        CurvePoint(minute=minute, games=100, p10=1, p25=2, p50=3, p75=4, p90=5)
        for minute in (5, 10)
    ]
    champions, curves, spikes = [], [], []
    for champion_id, name in enumerate(names, start=1):
        champion = Champion(champion_id=champion_id, key=name, name=name, roles=[Role.MIDDLE])
        champions.append(
            ChampionDetail(
                patch=patch,
                champion=champion,
                segments=[SegmentInfo(segment=segment, sample=sample)],
            )
        )
        curves.append(
            Curve(
                champion_id=champion_id,
                segment=segment,
                metric=Metric.CS,
                sample=sample,
                points=points,
                baseline=points,
            )
        )
        spike = Spike(
            kind="level",
            ref_id=6,
            label="Nivel 6",
            median_minute=8.5,
            delta=0.03,
            ci_low=0.01,
            ci_high=0.05,
            sample=sample,
        )
        spikes.append(SpikeList(champion_id=champion_id, segment=segment, spikes=[spike]))

    target = folder / release_id
    target.mkdir(exist_ok=True)
    release = Release(patch=patch, release_id=release_id, generated_at=generated_at, games=500)
    (target / "release.json").write_text(release.model_dump_json(), encoding="utf-8")
    for file_name, documents in (
        ("champions", champions),
        ("curves", curves),
        ("spikes", spikes),
    ):
        lines = "".join(document.model_dump_json() + "\n" for document in documents)
        (target / f"{file_name}.jsonl").write_text(lines, encoding="utf-8")
    return target


@pytest.fixture
def publish(tmp_path: Path) -> Callable[..., Path]:
    """`publish(patch, release_id, names, generated_at)` escribe una publicación y da su carpeta."""

    def make(
        patch: str = "16.24",
        release_id: str = "1624-20261219t1030",
        names: tuple[str, ...] = ("Zed", "Ahri"),
        generated_at: str = "2026-12-19T10:30:00Z",
    ) -> Path:
        return _publication(tmp_path, patch, release_id, names, generated_at)

    return make
