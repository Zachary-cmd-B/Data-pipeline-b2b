import pytest

from data_pipeline.config import Settings


def test_api_keys_are_split_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEYS", "cle1, cle2 ,")
    s = Settings(_env_file=None)
    assert [k.get_secret_value() for k in s.api_keys] == ["cle1", "cle2"]


def test_api_keys_are_hidden_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEYS", "ultra-secrete")
    assert "ultra-secrete" not in repr(Settings(_env_file=None))
