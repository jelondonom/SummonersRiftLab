"""Entorno de Alembic. La URL llega desde `srl_api.db.migrate`, nunca de un archivo."""

from alembic import context
from sqlalchemy import create_engine, pool
from srl_api.db.models import Base


def run_migrations() -> None:
    if context.is_offline_mode():
        # `sql=True`: escribe el SQL sin conectar a ninguna base.
        context.configure(dialect_name="postgresql", literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_engine(
        context.config.attributes["database_url"],
        poolclass=pool.NullPool,
        hide_parameters=True,
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
