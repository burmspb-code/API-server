"""Тесты конфигурации на основе переменных окружения."""

import pytest

from src.config import Settings

REQUIRED_ENV = {
    "API_USERNAME": "tester",
    "API_PASSWORD_HASH": "00" * 32,
    "API_PASSWORD_SALT": "11" * 16,
    "JWT_SECRET": "22" * 32,
    "HLS_TOKEN_SECRET": "33" * 32,
    "FRIGATE_BASE_URL": "http://frigate.test/",
    "GO2RTC_BASE_URL": "http://go2rtc.test",
    "MQTT_HOST": "mqtt.test",
    "PROFILES_PATH": "/tmp/.profiles",
    "STATE_PATH": "/tmp/state.json",
    "PENDING_PATH": "/tmp/pending.json",
    "OUTBOX_PATH": "/tmp/alarm-outbox",
}


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Обязательные значения и значения по умолчанию читаются из окружения."""
    for name, value in REQUIRED_ENV.items():
        monkeypatch.setenv(name, value)

    settings = Settings.from_env()

    assert settings.username == "tester"
    assert settings.jwt_expires_in == 2592000
    assert settings.hls_ttl == 300
    assert settings.frigate_base_url == "http://frigate.test"
    assert settings.max_events_limit == 200
    assert settings.profiles_path.name == ".profiles"
