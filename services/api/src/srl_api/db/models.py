"""Tablas de PostgreSQL (ADR 0004, sección 6).

Solo agregados: ninguna tabla guarda `match_id`, `player_key` ni PUUID.
Cada documento JSONB es la respuesta de la API tal cual; las columnas son su clave.
Un cambio aquí exige una migración nueva en `migrations/versions/`.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, MetaData, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Mínimos publicables. Deben coincidir con `srl_schemas.api` (hay un test que lo comprueba).
MIN_GAMES = 100
MIN_PLAYERS = 30


class Base(DeclarativeBase):
    # Nombres fijos para que las migraciones puedan referirse a cada restricción.
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        }
    )


def _release_key() -> Mapped[int]:
    """Parte de la clave que apunta a `releases`: al borrar un parche, cae todo lo suyo."""
    return mapped_column(ForeignKey("releases.patch_id", ondelete="CASCADE"), primary_key=True)


class Release(Base):
    """Publicación vigente de cada parche."""

    __tablename__ = "releases"

    patch_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # 16.24 -> 1624
    release_id: Mapped[str] = mapped_column(Text)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    games: Mapped[int]


class Champion(Base):
    __tablename__ = "champions"

    patch_id: Mapped[int] = _release_key()
    champion_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    doc: Mapped[dict[str, Any]] = mapped_column(JSONB)  # ChampionDetail


class Curve(Base):
    __tablename__ = "curves"
    __table_args__ = (
        CheckConstraint(f"games >= {MIN_GAMES} AND players >= {MIN_PLAYERS}", name="min_sample"),
    )

    patch_id: Mapped[int] = _release_key()
    champion_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    role: Mapped[str] = mapped_column(Text, primary_key=True)
    tier: Mapped[str] = mapped_column(Text, primary_key=True)
    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    metric: Mapped[str] = mapped_column(Text, primary_key=True)
    games: Mapped[int]
    players: Mapped[int]
    doc: Mapped[dict[str, Any]] = mapped_column(JSONB)  # Curve


class Spike(Base):
    __tablename__ = "spikes"

    patch_id: Mapped[int] = _release_key()
    champion_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    role: Mapped[str] = mapped_column(Text, primary_key=True)
    tier: Mapped[str] = mapped_column(Text, primary_key=True)
    platform: Mapped[str] = mapped_column(Text, primary_key=True)
    doc: Mapped[dict[str, Any]] = mapped_column(JSONB)  # SpikeList
