"""T0.2: requests from the Vercel domain are allowed; other origins are blocked."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

VERCEL = "https://career-agent.vercel.app"


@pytest.fixture
def client() -> TestClient:
    settings = Settings(
        allowed_origins=f"{VERCEL}, http://localhost:3000/",
        allowed_origin_regex=r"https://career-agent-[a-z0-9-]+\.vercel\.app",
    )
    return TestClient(create_app(settings))


def test_allowed_origin_gets_cors_header(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": VERCEL})
    assert response.headers.get("access-control-allow-origin") == VERCEL


def test_trailing_slash_in_setting_is_normalised(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_preview_url_matches_regex(client: TestClient) -> None:
    origin = "https://career-agent-git-phase-1-saumya.vercel.app"
    response = client.get("/health", headers={"Origin": origin})
    assert response.headers.get("access-control-allow-origin") == origin


@pytest.mark.parametrize(
    "origin", ["https://evil.example.com", "https://career-agent.vercel.app.evil.com"]
)
def test_other_origin_is_blocked(client: TestClient, origin: str) -> None:
    response = client.get("/health", headers={"Origin": origin})
    assert "access-control-allow-origin" not in response.headers


def test_preflight_from_other_origin_is_rejected(client: TestClient) -> None:
    response = client.options(
        "/health",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 400


def test_comma_separated_env_var_is_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://a.example.com,https://b.example.com")
    assert Settings().allowed_origins == ["https://a.example.com", "https://b.example.com"]
