import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from data_pipeline import clients as clients_mod
from data_pipeline.clients import create_client, find_active_client, hash_key, revoke_client
from data_pipeline.database import get_session_factory
from data_pipeline.models import ApiClient


def new_key(engine: Engine, nom: str = "ACME") -> str:
    with get_session_factory(engine)() as s, s.begin():
        return create_client(s, nom).key


def test_key_is_never_stored_in_clear(engine: Engine) -> None:
    key = new_key(engine)
    assert key.startswith("dpb_") and len(key) > 40
    with get_session_factory(engine)() as s:
        stored = s.scalar(select(ApiClient))
        assert stored.empreinte_cle == hash_key(key)
        assert key not in (stored.empreinte_cle, stored.prefixe_cle)
        assert stored.prefixe_cle == key[:12]


def test_find_active_client(engine: Engine) -> None:
    key = new_key(engine)
    with get_session_factory(engine)() as s:
        assert find_active_client(s, key).nom == "ACME"
        assert find_active_client(s, key[:-1] + ("A" if key[-1] != "A" else "B")) is None  # même préfixe
        assert find_active_client(s, "pas-une-cle") is None


def test_revoked_client_is_refused(engine: Engine) -> None:
    key = new_key(engine)
    with get_session_factory(engine)() as s, s.begin():
        assert revoke_client(s, key[:12]).revoque_le is not None
    with get_session_factory(engine)() as s:
        assert find_active_client(s, key) is None
        assert revoke_client(s, "dpb_inconnu") is None


# --- Via l'API --------------------------------------------------------------


def test_client_key_gives_access_and_tracks_last_call(client: TestClient, engine: Engine) -> None:
    key = new_key(engine)
    assert client.get("/entreprises", headers={"X-API-KEY": key}).status_code == 200
    with get_session_factory(engine)() as s:
        assert s.scalar(select(ApiClient)).dernier_appel is not None


def test_revocation_is_immediate_without_restart(client: TestClient, engine: Engine) -> None:
    key = new_key(engine)
    assert client.get("/entreprises", headers={"X-API-KEY": key}).status_code == 200
    with get_session_factory(engine)() as s, s.begin():
        revoke_client(s, key[:12])
    assert client.get("/entreprises", headers={"X-API-KEY": key}).status_code == 403


def test_unknown_client_key_is_refused(client: TestClient) -> None:
    assert client.get("/entreprises", headers={"X-API-KEY": "dpb_" + "x" * 43}).status_code == 403


# --- Ligne de commande -----------------------------------------------------


def test_cli_create_list_revoke(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(clients_mod, "get_session_factory", lambda: get_session_factory(engine))

    assert clients_mod.main(["lister"]) == 0
    assert "Aucun client" in capsys.readouterr().out

    assert clients_mod.main(["creer", "ACME Prospection"]) == 0
    out = capsys.readouterr().out
    key = next(line for line in out.splitlines() if line.startswith("dpb_"))

    assert clients_mod.main(["lister"]) == 0
    out = capsys.readouterr().out
    assert "ACME Prospection" in out and "actif" in out and key not in out

    assert clients_mod.main(["revoquer", key[:12]]) == 0
    assert clients_mod.main(["revoquer", "dpb_inconnu"]) == 1
    capsys.readouterr()
    clients_mod.main(["lister"])
    assert "révoqué" in capsys.readouterr().out
