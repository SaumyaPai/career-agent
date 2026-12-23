"""Setup checks and readable errors (T1.11): a wrong DATABASE_URL must say what to fix,
reach the browser with CORS headers, and never show the password."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.ai.llm import LLMRouter
from app.auth import TokenVerifier
from app.config import Settings
from app.diagnostics import GENERIC_DB_HINT, check_database, database_hint
from app.main import create_app
from tests.test_api import ISSUER, KEY, auth

ORIGIN = "https://career-agent-ochre.vercel.app"
# Nothing listens on port 1, so this fails fast without a network.
UNREACHABLE = "postgresql://postgres.ref:s3cret-pass@127.0.0.1:1/postgres"


def client(database_url: str | None, **extra) -> TestClient:
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        supabase_url="https://example.supabase.co",
        allowed_origins=[ORIGIN],
        **extra,
    )
    verifier = TokenVerifier(issuer=ISSUER, key_for_token=lambda _t: KEY.public_key())
    return TestClient(create_app(settings, verifier=verifier, llm=LLMRouter([])))


@pytest.mark.parametrize(
    ("message", "fragment"),
    [
        ('FATAL: password authentication failed for user "postgres.ref"', "password"),
        ("FATAL: Tenant or user not found", "username or region"),
        ('could not translate host name "db.x" to address', "address"),
        ("connection to server failed: Network is unreachable", "Session pooler"),
        ('invalid dsn: missing "=" after', "valid address"),
        ("something new", "Session pooler"),
    ],
)
def test_database_hints(message: str, fragment: str) -> None:
    assert fragment in database_hint(Exception(message))


def test_hint_never_repeats_the_message() -> None:
    hint = database_hint(Exception("password authentication failed; password=s3cret-pass"))
    assert "s3cret-pass" not in hint
    assert database_hint(Exception("?")) == GENERIC_DB_HINT


def test_check_database_missing_and_unreachable() -> None:
    assert check_database(None)["status"] == "missing"
    result = check_database(UNREACHABLE)
    assert result["status"] == "error"
    assert "s3cret-pass" not in str(result)


@pytest.mark.db
def test_check_database_tables(empty_db: str, migrated_db: str) -> None:
    assert check_database(migrated_db) == {"status": "ok"}


@pytest.mark.db
def test_check_database_without_tables(empty_db: str) -> None:
    result = check_database(empty_db)
    assert result["status"] == "error"
    assert "migrations" in result["hint"]


def test_setup_page_reports_each_part_without_secrets() -> None:
    body = client(UNREACHABLE, groq_api_key="gsk_secret_value").get("/health/setup").json()
    assert body["database"]["status"] == "error"
    assert body["login"] == {"status": "ok"}
    assert body["ai"]["groq"] == "ok"
    assert body["ai"]["gemini"] == "missing"
    text = str(body)
    assert "s3cret-pass" not in text and "gsk_secret_value" not in text


def test_bad_database_gives_readable_503_with_cors() -> None:
    r = client(UNREACHABLE).get("/me/profile", headers={**auth(uuid.uuid4()), "Origin": ORIGIN})
    assert r.status_code == 503
    assert r.headers["access-control-allow-origin"] == ORIGIN
    assert "DATABASE_URL" in r.json()["detail"] or "database" in r.json()["detail"].lower()
    assert "s3cret-pass" not in r.text


def test_unexpected_errors_reach_the_browser() -> None:
    c = client(None)

    @c.app.get("/boom")
    def boom() -> None:
        raise RuntimeError("kaboom")

    r = c.get("/boom", headers={"Origin": ORIGIN})
    assert r.status_code == 500
    assert r.headers["access-control-allow-origin"] == ORIGIN
    assert "kaboom" not in r.text


@pytest.mark.parametrize(
    ("url", "fragment"),
    [
        (
            "postgresql://postgres.ref:[Abc123]@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
            "square brackets",
        ),
        (
            "postgresql://postgres.ref:[YOUR-PASSWORD]@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
            "[YOUR-PASSWORD]",
        ),
        (
            '"postgresql://postgres.ref:Abc123@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"',
            "quotes",
        ),
        (
            " postgresql://postgres.ref:Abc123@aws-0-ap-south-1.pooler.supabase.com:5432/postgres\n",
            "spaces or a line break",
        ),
        (
            "postgresql://postgres:Abc123@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
            "postgres.<project ref>",
        ),
        (
            "postgresql://postgres.ref:Abc%23123@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
            "symbols",
        ),
        (
            "postgresql://postgres.ref:Abc123@aws-0-ap-south-1.pooler.supabase.com:6543/postgres",
            "Transaction pooler",
        ),
        ("postgresql://postgres:Abc123@db.ref.supabase.co:5432/postgres", "Direct connection"),
    ],
)
def test_describe_url_spots_paste_mistakes(url: str, fragment: str) -> None:
    from app.diagnostics import describe_url

    shape = describe_url(url)
    assert any(fragment in p for p in shape["problems"]), shape
    assert "Abc123" not in str(shape) and "Abc#123" not in str(shape)


def test_describe_url_clean() -> None:
    from app.diagnostics import describe_url

    shape = describe_url(
        "postgresql://postgres.ref:Abc123xyz@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    )
    assert shape["problems"] == ["No paste mistakes found."]
    assert shape["user"] == "postgres.ref"
    assert shape["password_length"] == 9
    assert "Abc123xyz" not in str(shape)


def test_setup_page_includes_address_shape_on_error() -> None:
    body = client(UNREACHABLE).get("/health/setup").json()
    assert body["database"]["address"]["host"] == "127.0.0.1"
    assert "s3cret-pass" not in str(body)
