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
