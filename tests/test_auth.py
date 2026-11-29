"""Tests for login, bearer authentication and rate limits."""

from fastapi import Depends
from fastapi.testclient import TestClient

from src.app import create_app, require_user
from src.config import Settings
from src.security import HLS_TOKEN_TYPE, create_token
from tests.conftest import TEST_PASSWORD

VALID_LOGIN = {"username": "tester", "password": TEST_PASSWORD}
INVALID_LOGIN = {"username": "tester", "password": "wrong-password"}


def protected_client(settings: Settings) -> TestClient:
    """Build a client exposing a test-only protected route."""
    app = create_app(settings)

    @app.get("/api/mib/test-protected")
    def protected(user: str = Depends(require_user)) -> dict[str, str]:
        """Return the authenticated subject."""
        return {"user": user}

    return TestClient(app)


def test_login_returns_token(client: TestClient, settings: Settings) -> None:
    """Valid credentials produce a usable access token."""
    response = client.post("/api/mib/auth/login", json=VALID_LOGIN)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.jwt_expires_in
    assert body["access_token"]

    guarded = protected_client(settings)
    result = guarded.get(
        "/api/mib/test-protected",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert result.status_code == 200
    assert result.json() == {"user": "tester"}


def test_login_rejects_bad_password(client: TestClient) -> None:
    """A wrong password is rejected with 401."""
    response = client.post("/api/mib/auth/login", json=INVALID_LOGIN)

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials"}


def test_login_rate_limit(client: TestClient) -> None:
    """The sixth login attempt from one IP is rejected with 429."""
    statuses = [
        client.post("/api/mib/auth/login", json=INVALID_LOGIN).status_code
        for _ in range(6)
    ]

    assert statuses == [401, 401, 401, 401, 401, 429]


def test_protected_route_requires_token(settings: Settings) -> None:
    """A protected route refuses requests without a bearer token."""
    response = protected_client(settings).get("/api/mib/test-protected")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_expired_token_is_rejected(settings: Settings) -> None:
    """An expired access token is rejected with 401."""
    token = create_token(settings.jwt_secret, "tester", "access", -1)
    response = protected_client(settings).get(
        "/api/mib/test-protected",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_hls_token_cannot_access_api(settings: Settings) -> None:
    """A token meant for HLS cannot authenticate API calls."""
    token = create_token(settings.jwt_secret, "tester", HLS_TOKEN_TYPE, 300)
    response = protected_client(settings).get(
        "/api/mib/test-protected",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_request_rate_limit_per_token(client: TestClient, settings: Settings) -> None:
    """The 61st request with one token is rejected with 429."""
    token = client.post("/api/mib/auth/login", json=VALID_LOGIN).json()["access_token"]
    guarded = protected_client(settings)
    headers = {"Authorization": f"Bearer {token}"}

    statuses = [
        guarded.get("/api/mib/test-protected", headers=headers).status_code
        for _ in range(61)
    ]

    assert statuses[:60] == [200] * 60
    assert statuses[60] == 429
