from fastapi.testclient import TestClient

from tests.conftest import TEST_KEY

AUTH = {"X-API-KEY": TEST_KEY}


def test_root_is_public(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["statut"] == "API active"


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_missing_key_returns_401(client: TestClient) -> None:
    assert client.get("/clients").status_code == 401


def test_wrong_key_returns_403(client: TestClient) -> None:
    assert client.get("/clients", headers={"X-API-KEY": "mauvaise"}).status_code == 403


def test_list_clients(client: TestClient) -> None:
    r = client.get("/clients", headers=AUTH)
    assert r.status_code == 200
    assert [c["id"] for c in r.json()] == [1, 2]


def test_filter_by_city_is_case_insensitive(client: TestClient) -> None:
    r = client.get("/clients", params={"ville": "gwen"}, headers=AUTH)
    assert [c["id"] for c in r.json()] == [1]


def test_pagination(client: TestClient) -> None:
    r = client.get("/clients", params={"limit": 1, "offset": 1}, headers=AUTH)
    assert [c["id"] for c in r.json()] == [2]


def test_limit_is_bounded(client: TestClient) -> None:
    assert client.get("/clients", params={"limit": 1000}, headers=AUTH).status_code == 422


def test_get_client(client: TestClient) -> None:
    r = client.get("/clients/2", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["nom"] == "Ervin"


def test_get_client_not_found(client: TestClient) -> None:
    assert client.get("/clients/999", headers=AUTH).status_code == 404


def test_ready_when_database_is_up(client: TestClient) -> None:
    assert client.get("/ready").json() == {"status": "ready"}


def test_ready_returns_503_when_database_is_down(client: TestClient) -> None:
    from sqlalchemy.exc import OperationalError

    from data_pipeline.api import app
    from data_pipeline.database import get_db

    class BrokenSession:
        def execute(self, *_args: object) -> None:
            raise OperationalError("SELECT 1", {}, Exception("connexion refusée"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    assert client.get("/ready").status_code == 503
