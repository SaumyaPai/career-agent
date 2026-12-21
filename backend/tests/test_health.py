"""T0.1: GET /health returns 200 with status ok and the app version."""

from fastapi.testclient import TestClient

from app import __version__
from app.config import Settings
from app.main import create_app


def test_health_returns_ok_and_version() -> None:
    client = TestClient(create_app(Settings(app_env="test")))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__, "env": "test"}


def test_unknown_route_is_404() -> None:
    client = TestClient(create_app(Settings()))
    assert client.get("/does-not-exist").status_code == 404
