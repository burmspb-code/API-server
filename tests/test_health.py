"""Tests for the health endpoint."""

from fastapi.testclient import TestClient

from src import __version__


def test_health_is_public(client: TestClient) -> None:
    """Health reports status and version without authentication."""
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__
    assert "time" in body
