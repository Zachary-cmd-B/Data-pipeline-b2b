import httpx
import pytest
from sqlalchemy import Engine, func, select

from data_pipeline.config import Settings
from data_pipeline.database import get_session_factory
from data_pipeline.etl import run_pipeline, transform
from data_pipeline.models import Client


def raw_user(id_: int, email: str = "a@exemple.fr", ville: str = "Paris") -> dict:
    return {
        "id": id_,
        "name": f"Client {id_}",
        "email": email,
        "address": {"city": ville},
        "company": {"name": f"Société {id_}"},
    }


def mock_client(payload: object, status: int = 200) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(status, json=payload)))


def count(engine: Engine) -> int:
    with get_session_factory(engine)() as s:
        return s.scalar(select(func.count()).select_from(Client))


def test_transform_flattens_and_validates() -> None:
    valides, rejetes = transform([raw_user(1, ville="  Lyon ")])
    assert rejetes == 0
    assert valides[0].ville == "Lyon"
    assert valides[0].entreprise == "Société 1"


def test_transform_rejects_invalid_rows() -> None:
    broken = {"id": 3, "name": "Sans adresse", "email": "x@y.fr"}
    valides, rejetes = transform([raw_user(1), raw_user(2, email="pas-un-email"), broken])
    assert [c.id for c in valides] == [1]
    assert rejetes == 2


def test_pipeline_loads_into_db(settings: Settings, engine: Engine) -> None:
    report = run_pipeline(settings, mock_client([raw_user(1), raw_user(2)]), engine)
    assert report.charges == 2
    assert count(engine) == 2


def test_pipeline_is_idempotent_and_updates(settings: Settings, engine: Engine) -> None:
    run_pipeline(settings, mock_client([raw_user(1), raw_user(2)]), engine)
    run_pipeline(settings, mock_client([raw_user(1, ville="Nice"), raw_user(2)]), engine)
    assert count(engine) == 2
    with get_session_factory(engine)() as s:
        assert s.get(Client, 1).ville == "Nice"


def test_pipeline_fails_on_http_error(settings: Settings, engine: Engine) -> None:
    with pytest.raises(httpx.HTTPStatusError):
        run_pipeline(settings, mock_client({"erreur": "x"}, status=500), engine)
    assert count(engine) == 0


def test_pipeline_rejects_unexpected_payload(settings: Settings, engine: Engine) -> None:
    with pytest.raises(ValueError, match="liste attendue"):
        run_pipeline(settings, mock_client({"pas": "une liste"}), engine)


def test_load_empty_list_is_noop(engine: Engine) -> None:
    from data_pipeline.etl import load

    assert load([], engine) == 0


def test_main_returns_error_code_on_failure(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    import data_pipeline.etl as etl

    def boom(_settings: Settings) -> None:
        raise httpx.ConnectError("source injoignable")

    monkeypatch.setattr(etl, "get_settings", lambda: settings)
    monkeypatch.setattr(etl, "run_pipeline", boom)
    assert etl.main() == 1


def test_main_returns_zero_on_success(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    import data_pipeline.etl as etl

    monkeypatch.setattr(etl, "get_settings", lambda: settings)
    monkeypatch.setattr(etl, "run_pipeline", lambda _settings: None)
    assert etl.main() == 0
