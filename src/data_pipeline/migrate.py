"""Applique les migrations Alembic sur la base configurée (DATABASE_URL).

Lancement : `python -m data_pipeline.migrate`
"""

import logging
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from data_pipeline.config import get_settings

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def alembic_config(database_url: str | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", database_url or get_settings().database_url)
    return cfg


def upgrade(database_url: str | None = None, revision: str = "head") -> None:
    command.upgrade(alembic_config(database_url), revision)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s - %(message)s")
    upgrade()
    return 0


if __name__ == "__main__":
    sys.exit(main())
