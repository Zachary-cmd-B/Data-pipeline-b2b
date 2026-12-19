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
from data_pipeline.models import Base, Entreprise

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
        sirene_api_url="https://source.test",
        request_interval_seconds=0,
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
                Entreprise(
                    siren="111111111",
                    nom="ALPHA BTP",
                    departement="69",
                    commune="LYON",
                    code_postal="69002",
                    code_naf="41.20A",
                    section_naf="F",
                    tranche_effectif="12",
                    effectif_min=20,
                    categorie="PME",
                ),
                Entreprise(
                    siren="222222222",
                    nom="BETA TRANSPORTS",
                    departement="69",
                    commune="VILLEURBANNE",
                    code_postal="69100",
                    code_naf="49.41A",
                    section_naf="H",
                    tranche_effectif="03",
                    effectif_min=6,
                    categorie="PME",
                ),
                Entreprise(
                    siren="333333333",
                    nom="GAMMA ÉNERGIE",
                    departement="13",
                    commune="MARSEILLE",
                    code_postal="13001",
                    code_naf="35.11Z",
                    section_naf="D",
                    tranche_effectif="41",
                    effectif_min=500,
                    categorie="ETI",
                ),
                Entreprise(
                    siren="444444444",
                    nom="DELTA BATIMENT",
                    departement="69",
                    commune="LYON",
                    code_postal="69003",
                    code_naf="41.20B",
                    section_naf="F",
                    tranche_effectif="21",
                    effectif_min=50,
                    categorie="PME",
                    opposition_prospection=True,
                ),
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
