import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool

from data_pipeline.api import app
from data_pipeline.config import Settings, get_settings
from data_pipeline.database import build_engine, get_db, get_session_factory, init_db
from data_pipeline.models import Base, Client

TEST_KEY = "cle-de-test"

# Par défaut les tests tournent sur SQLite en mémoire (rapide, sans dépendance).
# En CI, TEST_DATABASE_URL pointe vers un vrai PostgreSQL.
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="sqlite://",
        api_keys=[SecretStr(TEST_KEY)],
        source_url="https://source.test/users",
    )


@pytest.fixture
def engine() -> Iterator[Engine]:
    if TEST_DATABASE_URL:
        eng = build_engine(Settings(_env_file=None, database_url=TEST_DATABASE_URL).database_url)
        Base.metadata.drop_all(eng)
    else:
        eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    init_db(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def client(settings: Settings, engine: Engine) -> Iterator[TestClient]:
    with get_session_factory(engine)() as s, s.begin():
        s.add_all(
            [
                Client(id=1, nom="Leanne", email="l@ex.com", ville="Gwenborough", entreprise="Romaguera"),
                Client(id=2, nom="Ervin", email="e@ex.com", ville="Wisokyburgh", entreprise="Deckow"),
            ]
        )

    def _db() -> Iterator:
        with get_session_factory(engine)() as s:
            yield s

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = _db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
