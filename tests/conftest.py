from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool

from data_pipeline.api import app
from data_pipeline.config import Settings, get_settings
from data_pipeline.database import get_db, get_session_factory, init_db
from data_pipeline.models import Client

TEST_KEY = "cle-de-test"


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

    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    init_db(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def client(settings: Settings, engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    with get_session_factory(engine)() as s, s.begin():
        s.add_all(
            [
                Client(id=1, nom="Leanne", email="l@ex.com", ville="Gwenborough", entreprise="Romaguera"),
                Client(id=2, nom="Ervin", email="e@ex.com", ville="Wisokyburgh", entreprise="Deckow"),
            ]
        )

    def _db():
        with get_session_factory(engine)() as s:
            yield s

    monkeypatch.setattr("data_pipeline.api.init_db", lambda: None)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = _db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
