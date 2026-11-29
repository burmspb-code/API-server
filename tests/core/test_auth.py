"""Тесты входа, Bearer-аутентификации и лимитов запросов."""

from fastapi import Depends
from fastapi.testclient import TestClient

from src.app import create_app
from src.core.auth import HLS_TOKEN_TYPE, create_token, require_user
from src.settings import AppSettings
from tests.conftest import TEST_PASSWORD

VALID_LOGIN = {"username": "tester", "password": TEST_PASSWORD}
INVALID_LOGIN = {"username": "tester", "password": "wrong-password"}


def protected_client(settings: AppSettings) -> TestClient:
    """Собрать клиент с защищённым маршрутом только для тестов."""
    app = create_app(settings)

    @app.get("/api/mib/test-protected")
    def protected(user: str = Depends(require_user)) -> dict[str, str]:
        """Вернуть аутентифицированного субъекта."""
        return {"user": user}

    return TestClient(app)


def test_login_returns_token(client: TestClient, settings: AppSettings) -> None:
    """Корректные учётные данные дают рабочий токен доступа."""
    response = client.post("/api/mib/auth/login", json=VALID_LOGIN)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.core.jwt_expires_in
    assert body["access_token"]

    guarded = protected_client(settings)
    result = guarded.get(
        "/api/mib/test-protected",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert result.status_code == 200
    assert result.json() == {"user": "tester"}


def test_login_rejects_bad_password(client: TestClient) -> None:
    """Неверный пароль отклоняется с кодом 401."""
    response = client.post("/api/mib/auth/login", json=INVALID_LOGIN)

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials"}


def test_login_rate_limit(client: TestClient) -> None:
    """Шестая попытка входа с одного IP отклоняется с кодом 429."""
    statuses = [
        client.post("/api/mib/auth/login", json=INVALID_LOGIN).status_code
        for _ in range(6)
    ]

    assert statuses == [401, 401, 401, 401, 401, 429]


def test_protected_route_requires_token(settings: AppSettings) -> None:
    """Защищённый маршрут отклоняет запросы без Bearer-токена."""
    response = protected_client(settings).get("/api/mib/test-protected")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_expired_token_is_rejected(settings: AppSettings) -> None:
    """Истёкший токен доступа отклоняется с кодом 401."""
    token = create_token(settings.core.jwt_secret, "tester", "access", -1)
    response = protected_client(settings).get(
        "/api/mib/test-protected",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_hls_token_cannot_access_api(settings: AppSettings) -> None:
    """Токен для HLS не может аутентифицировать вызовы API."""
    token = create_token(settings.core.hls_secret, "tester", HLS_TOKEN_TYPE, 300)
    response = protected_client(settings).get(
        "/api/mib/test-protected",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_request_rate_limit_per_token(client: TestClient, settings: AppSettings) -> None:
    """61-й запрос с одним токеном отклоняется с кодом 429."""
    token = client.post("/api/mib/auth/login", json=VALID_LOGIN).json()["access_token"]
    guarded = protected_client(settings)
    headers = {"Authorization": f"Bearer {token}"}

    statuses = [
        guarded.get("/api/mib/test-protected", headers=headers).status_code
        for _ in range(61)
    ]

    assert statuses[:60] == [200] * 60
    assert statuses[60] == 429
