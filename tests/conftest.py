"""Общие фикстуры pytest и детерминированные тестовые секреты."""

import hashlib

import pytest
from fastapi.testclient import TestClient

from src.app import create_app
from src.settings import AppSettings

TEST_PASSWORD = "correct horse battery staple"
TEST_SALT = "11" * 16
TEST_HASH = hashlib.pbkdf2_hmac(
    "sha256",
    TEST_PASSWORD.encode("utf-8"),
    bytes.fromhex(TEST_SALT),
    200_000,
).hex()

TEST_ENV = {
    "API_USERNAME": "tester",
    "API_PASSWORD_HASH": TEST_HASH,
    "API_PASSWORD_SALT": TEST_SALT,
    "JWT_SECRET": "22" * 32,
    "HLS_TOKEN_SECRET": "33" * 32,
    "FRIGATE_BASE_URL": "http://frigate.test",
    "GO2RTC_BASE_URL": "http://go2rtc.test",
    "MQTT_HOST": "mqtt.test",
    "PROFILES_PATH": "/tmp/.profiles",
    "STATE_PATH": "/tmp/state.json",
    "PENDING_PATH": "/tmp/pending.json",
    "OUTBOX_PATH": "/tmp/alarm-outbox",
}


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch, tmp_path) -> AppSettings:
    """Вернуть настройки из детерминированных значений окружения."""
    for name, value in TEST_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("HEALTH_CHECKS_FILE", str(tmp_path / "health-checks.json"))
    monkeypatch.setenv("API_DB_PATH", str(tmp_path / "modules.db"))
    return AppSettings.from_env()


@pytest.fixture
def client(settings: AppSettings) -> TestClient:
    """Вернуть тестовый клиент с изолированным экземпляром приложения."""
    return TestClient(create_app(settings))
