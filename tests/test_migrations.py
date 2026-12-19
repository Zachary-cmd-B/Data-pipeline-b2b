"""Les migrations Alembic doivent produire exactement le schéma décrit par les modèles."""

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from data_pipeline.migrate import alembic_config
from data_pipeline.models import Base


def test_upgrade_matches_models_and_downgrade_works(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'migrations.db'}"
    cfg = alembic_config(url)

    command.upgrade(cfg, "head")
    engine = create_engine(url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f"Modèles et migrations divergent, lancer alembic revision --autogenerate : {diff}"

    command.downgrade(cfg, "base")
    assert "clients" not in inspect(engine).get_table_names()
    engine.dispose()
