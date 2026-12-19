"""Moteur SQLAlchemy et gestion des sessions."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from data_pipeline.config import get_settings
from data_pipeline.models import Base


def build_engine(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings().database_url)


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=engine or get_engine(), expire_on_commit=False)


def init_db(engine: Engine | None = None) -> None:
    """Crée les tables directement depuis les modèles. Réservé aux tests :
    le schéma réel est géré par les migrations Alembic (`python -m data_pipeline.migrate`)."""
    Base.metadata.create_all(engine or get_engine())


def get_db() -> Iterator[Session]:
    """Dépendance FastAPI : une session par requête, toujours fermée."""
    with get_session_factory()() as session:
        yield session
