"""Lecturas de la API. Siempre con parámetros enlazados y por clave primaria."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, Engine, Row, select

from srl_api.db.models import Champion, Curve, Release, Spike

Doc = dict[str, Any]


@contextmanager
def snapshot(engine: Engine) -> Iterator[Connection]:
    """Una foto fija: el `release_id` y los documentos salen de la misma publicación."""
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        yield connection


def releases(connection: Connection) -> Sequence[Row[int, str, datetime, int, datetime]]:
    """Del parche más nuevo al más antiguo."""
    query = select(
        Release.patch_id,
        Release.release_id,
        Release.generated_at,
        Release.games,
        Release.loaded_at,
    )
    return connection.execute(query.order_by(Release.patch_id.desc())).all()


def release_of(connection: Connection, patch_id: int | None) -> Row[int, str] | None:
    """La publicación del parche pedido o, sin parche, la del más nuevo."""
    query = select(Release.patch_id, Release.release_id)
    if patch_id is None:
        query = query.order_by(Release.patch_id.desc()).limit(1)
    else:
        query = query.where(Release.patch_id == patch_id)
    return connection.execute(query).first()


def champion_docs(connection: Connection, patch_id: int) -> Sequence[Doc]:
    return connection.scalars(select(Champion.doc).where(Champion.patch_id == patch_id)).all()


def champion_doc(connection: Connection, patch_id: int, champion_id: int) -> Doc | None:
    query = select(Champion.doc).where(
        Champion.patch_id == patch_id, Champion.champion_id == champion_id
    )
    doc: Doc | None = connection.scalar(query)
    return doc


def curve_doc(
    connection: Connection,
    patch_id: int,
    champion_id: int,
    role: str,
    tier: str,
    platform: str,
    metric: str,
) -> Doc | None:
    query = select(Curve.doc).where(
        Curve.patch_id == patch_id,
        Curve.champion_id == champion_id,
        Curve.role == role,
        Curve.tier == tier,
        Curve.platform == platform,
        Curve.metric == metric,
    )
    doc: Doc | None = connection.scalar(query)
    return doc


def spike_doc(
    connection: Connection,
    patch_id: int,
    champion_id: int,
    role: str,
    tier: str,
    platform: str,
) -> Doc | None:
    query = select(Spike.doc).where(
        Spike.patch_id == patch_id,
        Spike.champion_id == champion_id,
        Spike.role == role,
        Spike.tier == tier,
        Spike.platform == platform,
    )
    doc: Doc | None = connection.scalar(query)
    return doc
