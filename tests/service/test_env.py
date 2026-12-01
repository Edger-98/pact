import pytest

from pact_service.env import env_bool, env_int, env_list


def test_env_bool_parses_common_values(monkeypatch):
    monkeypatch.setenv("FLAG", "Yes")
    assert env_bool("FLAG") is True
    monkeypatch.setenv("FLAG", "off")
    assert env_bool("FLAG", default=True) is False


def test_env_bool_rejects_garbage(monkeypatch):
    monkeypatch.setenv("FLAG", "maybe")
    with pytest.raises(ValueError):
        env_bool("FLAG")


def test_env_int_and_list(monkeypatch):
    monkeypatch.setenv("PORT", "6543")
    monkeypatch.setenv("HOSTS", "a.example, b.example,,")
    assert env_int("PORT", 5432) == 6543
    assert env_list("HOSTS") == ["a.example", "b.example"]
    assert env_int("MISSING", 7) == 7
