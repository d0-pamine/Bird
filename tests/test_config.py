"""Tests for configuration loading and validation."""
from __future__ import annotations

import pytest

from app.config import ConfigError, Settings, build_settings

SECRET = "123456:super-secret-token-should-never-appear"


def _clean_env(monkeypatch):
    for var in ("BOT_TOKEN", "USER_X_ID", "USER_Y_ID", "TIMEZONE",
                "DELIVERY_HOUR", "DELIVERY_MINUTE", "DATABASE_URL"):
        monkeypatch.delenv(var, raising=False)


def test_loads_all_required_values(monkeypatch):
    _clean_env(monkeypatch)
    s = build_settings(
        _env_file=None,
        BOT_TOKEN=SECRET,
        USER_X_ID=111,
        USER_Y_ID=222,
    )
    assert s.bot_token == SECRET
    assert s.authorized_ids == frozenset({111, 222})
    assert s.timezone == "Asia/Tehran"


def test_recipient_mapping():
    s = Settings.model_construct(bot_token="x", user_x_id=111, user_y_id=222,
                                 timezone="Asia/Tehran", delivery_hour=18,
                                 delivery_minute=0, database_url="sqlite")
    assert s.recipient_of(111) == 222
    assert s.recipient_of(222) == 111
    with pytest.raises(ValueError):
        s.recipient_of(999)


def test_missing_bot_token_raises_config_error(monkeypatch):
    _clean_env(monkeypatch)
    with pytest.raises(ConfigError) as exc:
        build_settings(_env_file=None, USER_X_ID=111, USER_Y_ID=222)
    assert "BOT_TOKEN" in str(exc.value)


def test_missing_ids_listed(monkeypatch):
    _clean_env(monkeypatch)
    with pytest.raises(ConfigError) as exc:
        build_settings(_env_file=None, BOT_TOKEN=SECRET)
    message = str(exc.value)
    assert "USER_X_ID" in message and "USER_Y_ID" in message


def test_non_integer_id_is_reported(monkeypatch):
    _clean_env(monkeypatch)
    with pytest.raises(ConfigError) as exc:
        build_settings(_env_file=None, BOT_TOKEN=SECRET, USER_X_ID="abc", USER_Y_ID=222)
    assert "USER_X_ID" in str(exc.value)


def test_duplicate_users_rejected(monkeypatch):
    _clean_env(monkeypatch)
    with pytest.raises(ConfigError) as exc:
        build_settings(_env_file=None, BOT_TOKEN=SECRET, USER_X_ID=111, USER_Y_ID=111)
    assert "different" in str(exc.value)


def test_error_message_never_contains_token(monkeypatch):
    _clean_env(monkeypatch)
    # Trigger a validation failure while a token value is present.
    with pytest.raises(ConfigError) as exc:
        build_settings(_env_file=None, BOT_TOKEN=SECRET, USER_X_ID=111, USER_Y_ID="bad")
    assert SECRET not in str(exc.value)


def test_env_file_resolved_independently_of_cwd(tmp_path, monkeypatch):
    """Loading must find the project-root .env even from another directory."""
    _clean_env(monkeypatch)
    monkeypatch.chdir(tmp_path)  # cwd is now outside the project
    s = build_settings()  # reads the real project .env via absolute path
    assert s.bot_token  # present and non-empty
    assert s.user_x_id != s.user_y_id


def test_friendly_error_does_not_leak_token_value(monkeypatch):
    _clean_env(monkeypatch)
    # Even when a bad value type is given for a field, the message must not
    # contain the secret token string.
    with pytest.raises(ConfigError) as exc:
        build_settings(_env_file=None, BOT_TOKEN=SECRET, USER_X_ID="oops", USER_Y_ID=2)
    assert SECRET not in str(exc.value)
