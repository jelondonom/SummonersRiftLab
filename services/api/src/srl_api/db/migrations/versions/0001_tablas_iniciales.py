"""Tablas iniciales del ADR 0004: releases, champions, curves y spikes."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _release_key(table: str) -> tuple[sa.Column[int], sa.ForeignKeyConstraint]:
    return (
        sa.Column("patch_id", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(
            ["patch_id"],
            ["releases.patch_id"],
            name=f"fk_{table}_patch_id_releases",
            ondelete="CASCADE",
        ),
    )


def _text_keys(*names: str) -> list[sa.Column[str]]:
    return [sa.Column(name, sa.Text, nullable=False) for name in names]


def upgrade() -> None:
    op.create_table(
        "releases",
        sa.Column("patch_id", sa.Integer, autoincrement=False, nullable=False),
        sa.Column("release_id", sa.Text, nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "loaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("games", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("patch_id", name="pk_releases"),
    )
    op.create_table(
        "champions",
        *_release_key("champions"),
        sa.Column("champion_id", sa.Integer, autoincrement=False, nullable=False),
        sa.Column("doc", JSONB, nullable=False),
        sa.PrimaryKeyConstraint("patch_id", "champion_id", name="pk_champions"),
    )
    op.create_table(
        "curves",
        *_release_key("curves"),
        sa.Column("champion_id", sa.Integer, autoincrement=False, nullable=False),
        *_text_keys("role", "tier", "platform", "metric"),
        sa.Column("games", sa.Integer, nullable=False),
        sa.Column("players", sa.Integer, nullable=False),
        sa.Column("doc", JSONB, nullable=False),
        sa.PrimaryKeyConstraint(
            "patch_id", "champion_id", "role", "tier", "platform", "metric", name="pk_curves"
        ),
        sa.CheckConstraint("games >= 100 AND players >= 30", name=op.f("ck_curves_min_sample")),
    )
    op.create_table(
        "spikes",
        *_release_key("spikes"),
        sa.Column("champion_id", sa.Integer, autoincrement=False, nullable=False),
        *_text_keys("role", "tier", "platform"),
        sa.Column("doc", JSONB, nullable=False),
        sa.PrimaryKeyConstraint(
            "patch_id", "champion_id", "role", "tier", "platform", name="pk_spikes"
        ),
    )


def downgrade() -> None:
    for table in ("spikes", "curves", "champions", "releases"):
        op.drop_table(table)
