"""Migraciones: `python -m srl_api.db.migrate` lleva la base a la última versión.

Necesita `DATABASE_URL` de un usuario que pueda crear tablas. La API, en cambio,
debe arrancar con un usuario de solo lectura.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config

from srl_api.config import Settings

MIGRATIONS = Path(__file__).parent / "migrations"


def alembic_config(database_url: str) -> Config:
    """Configuración en código: no hace falta `alembic.ini`, tampoco en la imagen Docker."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.attributes["database_url"] = database_url
    return config


def main() -> None:
    url = Settings.from_env().database_url
    if url is None:
        raise SystemExit("Falta DATABASE_URL")
    command.upgrade(alembic_config(url.get_secret_value()), "head")


if __name__ == "__main__":
    main()
