import csv
import io

from fastapi.testclient import TestClient

from tests.conftest import TEST_KEY

AUTH = {"X-API-KEY": TEST_KEY}


def sirens(r) -> list[str]:
    return [e["siren"] for e in r.json()]


def test_root_is_public(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["statut"] == "API active"


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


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


def test_missing_key_returns_401(client: TestClient) -> None:
    assert client.get("/entreprises").status_code == 401


def test_wrong_key_returns_403(client: TestClient) -> None:
    assert client.get("/entreprises", headers={"X-API-KEY": "mauvaise"}).status_code == 403


def test_list_sorted_by_name_with_total(client: TestClient) -> None:
    r = client.get("/entreprises", headers=AUTH)
    assert r.status_code == 200
    assert sirens(r) == ["111111111", "222222222", "333333333"]
    assert r.headers["X-Total-Count"] == "3"


def test_effectif_label_is_exposed(client: TestClient) -> None:
    r = client.get("/entreprises/111111111", headers=AUTH)
    assert r.json()["effectif"] == "20 à 49 salariés"


def test_filter_departement_and_section(client: TestClient) -> None:
    r = client.get("/entreprises", params={"departement": "69", "section": "f"}, headers=AUTH)
    assert sirens(r) == ["111111111"]


def test_filter_naf_prefix(client: TestClient) -> None:
    assert sirens(client.get("/entreprises", params={"code_naf": "49.4"}, headers=AUTH)) == ["222222222"]


def test_filter_effectif_min(client: TestClient) -> None:
    r = client.get("/entreprises", params={"effectif_min": 10}, headers=AUTH)
    assert sirens(r) == ["111111111", "333333333"]


def test_filter_commune_and_name_case_insensitive(client: TestClient) -> None:
    assert sirens(client.get("/entreprises", params={"commune": "villeur"}, headers=AUTH)) == ["222222222"]
    assert sirens(client.get("/entreprises", params={"q": "gamma"}, headers=AUTH)) == ["333333333"]


def test_filter_categorie_is_validated(client: TestClient) -> None:
    assert sirens(client.get("/entreprises", params={"categorie": "ETI"}, headers=AUTH)) == ["333333333"]
    assert client.get("/entreprises", params={"categorie": "XXL"}, headers=AUTH).status_code == 422


def test_pagination_keeps_total(client: TestClient) -> None:
    r = client.get("/entreprises", params={"limit": 1, "offset": 1}, headers=AUTH)
    assert sirens(r) == ["222222222"]
    assert r.headers["X-Total-Count"] == "3"


def test_limit_is_bounded(client: TestClient) -> None:
    assert client.get("/entreprises", params={"limit": 1000}, headers=AUTH).status_code == 422


def test_get_entreprise_not_found_and_invalid_siren(client: TestClient) -> None:
    assert client.get("/entreprises/999999999", headers=AUTH).status_code == 404
    assert client.get("/entreprises/abc", headers=AUTH).status_code == 422


def test_export_csv(client: TestClient) -> None:
    r = client.get("/entreprises/export.csv", params={"departement": "69"}, headers=AUTH)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text.lstrip("\ufeff")), delimiter=";"))
    assert [row["siren"] for row in rows] == ["111111111", "222222222"]
    assert rows[0]["effectif"] == "20 à 49 salariés"


def test_opposed_companies_are_hidden_by_default(client: TestClient) -> None:
    r = client.get("/entreprises", params={"departement": "69"}, headers=AUTH)
    assert "444444444" not in sirens(r)
    assert r.headers["X-Total-Count"] == "2"


def test_opposed_companies_on_explicit_request(client: TestClient) -> None:
    r = client.get("/entreprises", params={"departement": "69", "inclure_opposees": True}, headers=AUTH)
    assert sirens(r) == ["111111111", "222222222", "444444444"]
    assert r.json()[2]["opposition_prospection"] is True


def test_opposed_companies_never_exported(client: TestClient) -> None:
    r = client.get("/entreprises/export.csv", params={"inclure_opposees": True}, headers=AUTH)
    assert "444444444" not in r.text
    assert "opposition_prospection" not in r.text.splitlines()[0]


def test_lookup_by_siren_shows_opposition_flag(client: TestClient) -> None:
    assert client.get("/entreprises/444444444", headers=AUTH).json()["opposition_prospection"] is True


def test_export_requires_key(client: TestClient) -> None:
    assert client.get("/entreprises/export.csv").status_code == 401
