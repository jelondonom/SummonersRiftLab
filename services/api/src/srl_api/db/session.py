"""Conexión a PostgreSQL."""

import logging

from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.exc import SQLAlchemyError

from srl_api.db.models import Release

logger = logging.getLogger("srl_api.db")

# Una base caída debe notarse rápido, no colgar las peticiones.
CONNECT_TIMEOUT_S = 3
STATEMENT_TIMEOUT_MS = 3000


def build_engine(database_url: SecretStr) -> Engine:
    """Motor de la API. No conecta todavía: la API arranca aunque la base no esté.

    La sesión nace en solo lectura para evitar escrituras por error. No sustituye al
    usuario de base de solo lectura que exige el ADR 0004.
    """
    return create_engine(
        database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_timeout=CONNECT_TIMEOUT_S,
        # Los errores de SQLAlchemy no incluirán los valores enviados.
        hide_parameters=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_S,
            "options": (
                f"-c statement_timeout={STATEMENT_TIMEOUT_MS} -c default_transaction_read_only=on"
            ),
        },
    )


def has_published_data(engine: Engine) -> bool:
    """True si la base responde, tiene las tablas y hay al menos una publicación."""
    try:
        with engine.connect() as connection:
            return connection.execute(select(Release.patch_id).limit(1)).first() is not None
    except SQLAlchemyError as exc:
        # Solo el tipo: el mensaje lleva host y usuario.
        logger.warning("database_unavailable: %s", type(exc).__name__)
        return False
