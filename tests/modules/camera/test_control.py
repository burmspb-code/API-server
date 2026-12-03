"""Тесты управления профилем через MQTT."""

import json
from dataclasses import replace

from fastapi.testclient import TestClient

from src.app import create_app
from src.modules.camera.infrastructure.mqtt import MqttError
from src.settings import AppSettings
from tests.conftest import TEST_PASSWORD

PROFILE_JSON = json.dumps(
    {
        "active": "armed",
        "last_activated": {"armed": 1795423787.905332, "disarmed": 1795885642.140483},
    }
)


class FakeMqtt:
    """Заглушка MQTT-клиента с возможностью симулировать сбой."""

    def __init__(self, error: bool = False) -> None:
        """Подготовить журнал публикаций и признак ошибки."""
        self.published: list[str] = []
        self.error = error

    def publish(self, profile: str) -> None:
        """Записать команду и при необходимости завершиться ошибкой."""
        self.published.append(profile)
        if self.error:
            raise MqttError("broker offline")


def make_client(
    settings: AppSettings,
    tmp_path,
    fake: FakeMqtt,
    active: str = "armed",
) -> TestClient:
    """Собрать клиент с фиктивным MQTT и файлом профиля."""
    local_settings = replace(
        settings,
        modules={
            **settings.modules,
            "camera": replace(
                settings.modules["camera"],
                profiles_path=tmp_path / ".profiles",
                profile_settle_seconds=0.0,
            ),
        },
    )
    local_settings.modules["camera"].profiles_path.write_text(PROFILE_JSON, encoding="utf-8")
    if active != "armed":
        data = json.loads(PROFILE_JSON)
        data["active"] = active
        local_settings.modules["camera"].profiles_path.write_text(
            json.dumps(data),
            encoding="utf-8",
        )
    app = create_app(local_settings)
    app.state.mqtt = fake
    return TestClient(app)


def access_headers(client: TestClient) -> dict[str, str]:
    """Выполнить вход и вернуть заголовок Authorization."""
    response = client.post(
        "/api/mib/auth/login",
        json={"username": "tester", "password": TEST_PASSWORD},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_control_confirms_profile(settings: AppSettings, tmp_path) -> None:
    """Команда публикуется и подтверждается временем из файла."""
    fake = FakeMqtt()
    client = make_client(settings, tmp_path, fake)
    response = client.post(
        "/api/mib/camera/control",
        json={"profile": "armed"},
        headers=access_headers(client),
    )

    assert response.status_code == 200
    assert response.json() == {
        "profile": "armed",
        "ok": True,
        "changed_at": 1795423787.905332,
    }
    assert fake.published == ["armed"]


def test_control_rejects_unknown_profile(settings: AppSettings, tmp_path) -> None:
    """Посторонняя команда не допускается."""
    fake = FakeMqtt()
    client = make_client(settings, tmp_path, fake)
    response = client.post(
        "/api/mib/camera/control",
        json={"profile": "record"},
        headers=access_headers(client),
    )

    assert response.status_code == 422
    assert fake.published == []


def test_control_returns_503_when_mqtt_fails(settings: AppSettings, tmp_path) -> None:
    """Недоступный брокер даёт 503."""
    client = make_client(settings, tmp_path, FakeMqtt(error=True))
    response = client.post(
        "/api/mib/camera/control",
        json={"profile": "armed"},
        headers=access_headers(client),
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Control unavailable"}


def test_control_returns_503_without_confirmation(
    settings: AppSettings,
    tmp_path,
) -> None:
    """Если файл не подтвердил команду, возвращается 503."""
    client = make_client(settings, tmp_path, FakeMqtt(), active="disarmed")
    response = client.post(
        "/api/mib/camera/control",
        json={"profile": "armed"},
        headers=access_headers(client),
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Profile confirmation failed"}


def test_control_requires_token(settings: AppSettings, tmp_path) -> None:
    """Управление доступно только с токеном."""
    client = make_client(settings, tmp_path, FakeMqtt())

    assert (
        client.post(
            "/api/mib/camera/control",
            json={"profile": "armed"},
        ).status_code
        == 401
    )
