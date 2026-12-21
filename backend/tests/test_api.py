"""API tests: login checks (T1.6), resume upload (T1.3/T1.4), tracks and the limit (T1.9)."""

import time
import uuid

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.ai.llm import LLMRouter
from app.auth import TokenVerifier
from app.config import Settings
from app.main import create_app
from tests.fakes import FakeProvider
from tests.fixtures import sample_resume

ISSUER = "https://example.supabase.co/auth/v1"
KEY = ec.generate_private_key(ec.SECP256R1())


def token(sub: uuid.UUID, *, key=KEY, exp_in: int = 3600, aud: str = "authenticated") -> str:
    now = int(time.time())
    claims = {"sub": str(sub), "aud": aud, "iss": ISSUER, "iat": now, "exp": now + exp_in}
    return jwt.encode(claims, key, algorithm="ES256")


def auth(sub: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {token(sub)}"}


def make_client(database_url: str | None, llm: LLMRouter | None = None) -> TestClient:
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        supabase_url="https://example.supabase.co",
        groq_api_key=None,
        gemini_api_key=None,
    )
    verifier = TokenVerifier(issuer=ISSUER, key_for_token=lambda _t: KEY.public_key())
    return TestClient(create_app(settings, verifier=verifier, llm=llm or LLMRouter([])))


@pytest.fixture
def users(migrated_db: str) -> tuple[uuid.UUID, uuid.UUID]:
    a, b = uuid.uuid4(), uuid.uuid4()
    with psycopg.connect(migrated_db, autocommit=True) as conn:
        conn.execute(
            "insert into auth.users (id, email) "
            "values (%s, 'a@example.com'), (%s, 'b@example.com')",
            (a, b),
        )
    return a, b


@pytest.fixture
def client(migrated_db: str) -> TestClient:
    return make_client(migrated_db)


# ---- T1.6: login required -----------------------------------------------------------

PROTECTED = [
    ("get", "/me/profile"),
    ("put", "/me/profile"),
    ("post", "/me/resume"),
    ("get", "/me/tracks"),
    ("post", "/me/tracks"),
    ("patch", f"/me/tracks/{uuid.uuid4()}"),
    ("delete", f"/me/tracks/{uuid.uuid4()}"),
    ("post", "/me/tracks/custom-draft"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_protected_routes_need_login(method: str, path: str) -> None:
    c = make_client(None)
    assert getattr(c, method)(path).status_code == 401


def test_bad_tokens_are_refused() -> None:
    c = make_client(None)
    me = uuid.uuid4()
    other_key = ec.generate_private_key(ec.SECP256R1())
    for bad in (
        token(me, exp_in=-10),  # expired
        token(me, key=other_key),  # wrong signer
        token(me, aud="anon"),  # wrong audience
        "not-a-token",
    ):
        r = c.get("/me/tracks", headers={"Authorization": f"Bearer {bad}"})
        assert r.status_code == 401, bad
        assert "sign in" in r.json()["detail"].lower()


def test_login_not_configured_gives_503() -> None:
    app = create_app(Settings(_env_file=None, supabase_url=None), llm=LLMRouter([]))
    r = TestClient(app).get("/me/tracks", headers={"Authorization": "Bearer x"})
    assert r.status_code == 503


def test_presets_are_public() -> None:
    r = make_client(None).get("/tracks/presets")
    assert r.status_code == 200
    slugs = {p["slug"] for p in r.json()}
    assert {"ai-pm", "growth-pm", "sde", "business-analyst"} <= slugs


# ---- T1.3 / T1.4: resume upload -----------------------------------------------------


@pytest.mark.db
def test_upload_pdf_creates_profile(client: TestClient, users) -> None:
    a, _ = users
    files = {"file": ("resume.pdf", sample_resume.as_pdf(), "application/pdf")}
    r = client.post("/me/resume", files=files, headers=auth(a))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["extraction"] == "rules"  # no AI keys in tests
    assert body["resume"]["version"] == 1
    profile = body["profile"]
    assert "SQL" in profile["skills"]
    summary = profile["anonymised_summary"]
    assert "Asha" not in summary and "asha.rao@example.com" not in summary

    r2 = client.post("/me/resume", files=files, headers=auth(a))
    assert r2.json()["resume"]["version"] == 2
    got = client.get("/me/profile", headers=auth(a)).json()
    assert got["resume"]["version"] == 2


@pytest.mark.db
def test_upload_uses_ai_when_available(migrated_db: str, users) -> None:
    a, _ = users
    fake = FakeProvider(
        reply={"full_name": "Asha Rao", "skills": ["SQL", "Figma", "Telepathy"], "experience": []}
    )
    c = make_client(migrated_db, LLMRouter([fake]))
    files = {"file": ("r.docx", sample_resume.as_docx(), "application/octet-stream")}
    r = c.post("/me/resume", files=files, headers=auth(a))
    assert r.status_code == 201, r.text
    assert r.json()["extraction"] == "ai"
    assert "Telepathy" not in r.json()["profile"]["skills"]  # not in resume: dropped


@pytest.mark.db
@pytest.mark.parametrize(
    ("data", "fragment"),
    [
        (b"", "empty"),
        (b"hello world, not a resume", "pdf or a word"),
        ("png", "pdf or a word"),
        ("scanned", "scanned"),
        (b"%PDF-1.4" + b"0" * (5 * 1024 * 1024 + 10), "5 mb"),
    ],
)
def test_upload_rejections(client: TestClient, users, data, fragment: str) -> None:
    a, _ = users
    if data == "png":
        data = sample_resume.as_png()
    elif data == "scanned":
        data = sample_resume.as_scanned_pdf()
    r = client.post("/me/resume", files={"file": ("x", data)}, headers=auth(a))
    assert r.status_code == 400
    assert fragment in r.json()["detail"].lower()
    assert client.get("/me/profile", headers=auth(a)).json() == {"profile": None, "resume": None}


@pytest.mark.db
def test_edit_profile_recomputes_summary(client: TestClient, users) -> None:
    a, _ = users
    assert client.put("/me/profile", json={"skills": ["SQL"]}, headers=auth(a)).status_code == 404
    files = {"file": ("resume.pdf", sample_resume.as_pdf(), "application/pdf")}
    client.post("/me/resume", files=files, headers=auth(a))
    edited = {"full_name": "Asha Rao", "skills": ["Roadmapping", "SQL"], "years_experience": 2}
    r = client.put("/me/profile", json=edited, headers=auth(a))
    assert r.status_code == 200
    p = r.json()["profile"]
    assert p["skills"] == ["Roadmapping", "SQL"]
    assert "Roadmapping" in p["anonymised_summary"]


# ---- T1.6: users only see their own data ---------------------------------------------


@pytest.mark.db
def test_users_cannot_see_or_change_each_other(client: TestClient, users) -> None:
    a, b = users
    files = {"file": ("resume.pdf", sample_resume.as_pdf(), "application/pdf")}
    client.post("/me/resume", files=files, headers=auth(a))
    track = client.post("/me/tracks", json={"preset_slug": "ai-pm"}, headers=auth(a)).json()

    assert client.get("/me/profile", headers=auth(b)).json() == {"profile": None, "resume": None}
    assert client.get("/me/tracks", headers=auth(b)).json() == []
    tid = track["id"]
    assert (
        client.patch(f"/me/tracks/{tid}", json={"priority": 3}, headers=auth(b)).status_code == 404
    )
    assert client.delete(f"/me/tracks/{tid}", headers=auth(b)).status_code == 404
    assert client.get("/me/tracks", headers=auth(a)).json()[0]["priority"] == 1


# ---- T1.9: tracks and the 3-active limit ---------------------------------------------


@pytest.mark.db
def test_track_crud_and_limit(client: TestClient, users) -> None:
    a, _ = users
    h = auth(a)
    prefs = {"cities": ["Bangalore", "Mumbai", "Hyderabad"], "industries": ["SaaS"]}
    ids = []
    for slug in ("ai-pm", "growth-pm", "product-manager"):
        r = client.post("/me/tracks", json={"preset_slug": slug, **prefs}, headers=h)
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    assert r.json()["cities"] == ["Bangalore", "Mumbai", "Hyderabad"]
    assert r.json()["keywords"]  # copied from the preset

    r = client.post("/me/tracks", json={"preset_slug": "sde"}, headers=h)
    assert r.status_code == 409
    assert "up to 3" in r.json()["detail"]

    # a paused 4th is fine; activating it is refused until one is paused
    r = client.post("/me/tracks", json={"preset_slug": "sde", "active": False}, headers=h)
    assert r.status_code == 201
    fourth = r.json()["id"]

    def set_active(tid: str, on: bool) -> int:
        return client.patch(f"/me/tracks/{tid}", json={"active": on}, headers=h).status_code

    assert set_active(fourth, True) == 409
    assert set_active(ids[0], False) == 200
    assert set_active(fourth, True) == 200

    # re-saving an already-active track does not count against itself
    assert set_active(ids[1], True) == 200

    assert client.delete(f"/me/tracks/{ids[2]}", headers=h).status_code == 204
    assert len(client.get("/me/tracks", headers=h).json()) == 3


@pytest.mark.db
def test_track_validation(client: TestClient, users) -> None:
    a, _ = users
    h = auth(a)
    bad = [
        {"preset_slug": "nope"},
        {},
        {"preset_slug": "ai-pm", "cities": ["a", "b", "c", "d", "e", "f"]},
        {"preset_slug": "ai-pm", "min_years": 5, "max_years": 2},
        {"preset_slug": "ai-pm", "priority": 4},
    ]
    for body in bad:
        assert client.post("/me/tracks", json=body, headers=h).status_code in (404, 422), body
    custom = {
        "fields": {
            "name": "Solutions Engineer",
            "title_synonyms": ["Solutions Engineer"],
            "keywords": ["APIs", "demos"],
        },
        "cities": ["Bangalore"],
    }
    r = client.post("/me/tracks", json=custom, headers=h)
    assert r.status_code == 201
    assert r.json()["preset_slug"] is None


def test_custom_draft_errors_are_friendly() -> None:
    c = make_client(None)  # no AI configured
    me = uuid.uuid4()
    jd = "Solutions engineer role working with APIs and customer demos. " * 5
    r = c.post(
        "/me/tracks/custom-draft",
        json={"name": "Solutions Engineer", "job_descriptions": [jd, jd]},
        headers=auth(me),
    )
    assert r.status_code == 400
    assert r.json()["detail"]
