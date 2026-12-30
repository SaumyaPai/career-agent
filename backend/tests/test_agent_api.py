"""Daily agent with a real database and fake job boards, push service and Supabase:
run endpoint (T4.1), no duplicates (T4.2), failing source (T4.3), test push (T4.6),
invites (T4.7), two people one fetch (T4.8)."""

import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import psycopg
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.agent import daily
from app.agent.push import _b64e
from app.ai.llm import LLMRouter
from app.auth import TokenVerifier
from app.config import Settings
from app.main import create_app
from tests.test_api import ISSUER, KEY, auth
from tests.test_jobs_api import RECENT, add_track

pytestmark = pytest.mark.db
REAL_RUN = daily.run
FAKE_CRON = "fake-cron-value"  # made up for tests
# 02:00 UTC is 07:30 in India: past the default 7:00 digest hour.
MORNING = datetime(2026, 12, 30, 2, 0, tzinfo=UTC)


class Fakes:
    """Records every outgoing request; answers like the real services."""

    def __init__(self, db_url: str):
        self.db_url = db_url
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host, path = request.url.host, request.url.path
        if host == "web.push.apple.com":
            return httpx.Response(201)
        if host == "api.brevo.com":
            return httpx.Response(201, json={"messageId": "1"})
        if host == "example.supabase.co" and path == "/auth/v1/admin/users":
            body = __import__("json").loads(request.content)
            uid = uuid.uuid4()
            with psycopg.connect(self.db_url, autocommit=True) as conn:
                conn.execute("insert into auth.users (id, email) values (%s, %s)",
                             (uid, body["email"]))  # fmt: skip
            return httpx.Response(200, json={"id": str(uid), "email": body["email"]})
        if "lever" in host:
            return httpx.Response(503)
        if "greenhouse" in host and path.startswith("/v1/boards/okta/"):
            job = {"absolute_url": "https://boards.greenhouse.io/okta/jobs/1",
                   "updated_at": RECENT, "first_published": RECENT}  # fmt: skip
            return httpx.Response(200, json={"jobs": [
                {**job, "id": 1, "title": "AI Product Manager", "location": {"name": "Bengaluru"},
                 "content": "Own LLM features. 0-2 years. SQL, PRD, A/B testing. B2B SaaS."},
                {**job, "id": 2, "title": "Software Engineer", "location": {"name": "Bengaluru"},
                 "content": "Python, Java, REST APIs, data structures. 0-2 years."},
            ]})  # fmt: skip
        return httpx.Response(200, json={"jobs": []})

    def count(self, host_part: str) -> int:
        return sum(1 for r in self.requests if host_part in r.url.host)


def make_client(db_url: str, **settings) -> tuple[TestClient, Fakes]:
    fakes = Fakes(db_url)
    base = dict(
        _env_file=None, database_url=db_url, supabase_url="https://example.supabase.co",
        groq_api_key=None, gemini_api_key=None, cron_secret=FAKE_CRON,
        supabase_secret_key="sb_secret_test", app_url="https://app.example",
    )  # fmt: skip
    app = create_app(
        Settings(**{**base, **settings}),
        verifier=TokenVerifier(issuer=ISSUER, key_for_token=lambda _t: KEY.public_key()),
        llm=LLMRouter([]),
        http_client=lambda: httpx.Client(transport=httpx.MockTransport(fakes)),
    )
    return TestClient(app), fakes


def phone_subscription() -> dict:
    browser = ec.generate_private_key(ec.SECP256R1())
    raw = browser.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return {
        "endpoint": f"https://web.push.apple.com/{uuid.uuid4().hex}",
        "keys": {"p256dh": _b64e(raw), "auth": _b64e(b"0123456789abcdef")},
        "device": "iPhone",
    }


def run(client: TestClient, monkeypatch, when: datetime, secret: str | None = FAKE_CRON):
    real = REAL_RUN  # the unpatched run, so repeated calls don't stack
    monkeypatch.setattr(daily, "run", lambda *a, **kw: real(*a, **{**kw, "now": when}))
    headers = {"X-Cron-Secret": secret} if secret else {}
    return client.post("/internal/run", headers=headers)


def test_run_needs_the_secret(migrated_db: str, monkeypatch) -> None:
    """T4.1: no or a wrong secret: 401 and nothing runs."""
    client, fakes = make_client(migrated_db)
    assert run(client, monkeypatch, MORNING, None).status_code == 401
    assert run(client, monkeypatch, MORNING, "wrong").status_code == 401
    unset, _ = make_client(migrated_db, cron_secret=None)
    assert run(unset, monkeypatch, MORNING).status_code == 503
    assert fakes.requests == []
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute("select count(*) from public.agent_runs").fetchone() == (0,)


def test_morning_run_sends_once_and_skips_failures(migrated_db: str, users, monkeypatch) -> None:
    """T4.2 and T4.3: one digest a day, pushed to the phone; Lever failing is logged."""
    a, _ = users
    client, fakes = make_client(migrated_db)
    add_track(client, a, "ai-pm")
    sub = phone_subscription()
    assert client.post("/me/push/subscribe", json=sub, headers=auth(a)).status_code == 201

    early = run(client, monkeypatch, MORNING - timedelta(hours=1)).json()  # 06:30 IST
    assert early["due"] == 0 and fakes.count("greenhouse") == 0

    stats = run(client, monkeypatch, MORNING).json()
    assert (stats["due"], stats["digests"], stats["push"], stats["errors"]) == (1, 1, 1, 0)
    assert stats["sources"]["lever"]["errors"]  # T4.3: logged, run finished
    digest = client.get("/me/digest", headers=auth(a)).json()
    assert digest["digest_date"] == "2026-12-30"
    jobs = [j["title"] for t in digest["content"]["tracks"] for j in t["jobs"]]
    assert jobs == ["AI Product Manager"]
    assert digest["sent"]["push"]["sent"] == 1
    pushes = [r for r in fakes.requests if r.url.host == "web.push.apple.com"]
    assert len(pushes) == 1 and pushes[0].headers["Content-Encoding"] == "aes128gcm"

    # Run again the same morning: nobody due, nothing fetched or sent again (T4.2).
    before = len(fakes.requests)
    again = run(client, monkeypatch, MORNING + timedelta(hours=1)).json()
    assert again["due"] == 0 and len(fakes.requests) == before
    # Run now from Settings returns the same digest, not a second one.
    real_for = daily.run_for
    later = MORNING + timedelta(hours=2)
    monkeypatch.setattr(daily, "run_for", lambda *a, **kw: real_for(*a, **{**kw, "now": later}))
    same = client.post("/me/digest/run", headers=auth(a)).json()
    assert same["id"] == digest["id"]
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute("select count(*) from public.digests").fetchone() == (1,)
        n_jobs = conn.execute("select count(*) from public.jobs").fetchone()[0]

    # Next morning: the same job isn't repeated in the new digest.
    run(client, monkeypatch, MORNING + timedelta(days=1))
    nxt = client.get("/me/digest", headers=auth(a)).json()
    assert nxt["digest_date"] == "2026-12-31" and nxt["content"]["empty"]
    with psycopg.connect(migrated_db) as conn:
        assert conn.execute("select count(*) from public.jobs").fetchone()[0] == n_jobs


def test_two_people_one_fetch_own_digests(migrated_db: str, users, monkeypatch) -> None:
    """T4.8: each digest holds only that person's tracks; shared sources fetched once."""
    a, b = users
    client, fakes = make_client(migrated_db, brevo_api_key="k", digest_from_email="me@x.co")
    add_track(client, a, "ai-pm")
    add_track(client, b, "sde", cities=["Bangalore"])
    client.put("/me/settings", json={"digest_hour": 7, "timezone": "Asia/Kolkata",
                                    "push_enabled": False, "email_enabled": True},
               headers=auth(b))  # fmt: skip
    stats = run(client, monkeypatch, MORNING).json()
    assert stats["due"] == 2 and stats["digests"] == 2 and stats["email"] == 1
    paths = Counter(r.url.path for r in fakes.requests if "greenhouse" in r.url.host)
    assert paths["/v1/boards/okta/jobs"] == 1  # both follow Okta: asked once
    da = client.get("/me/digest", headers=auth(a)).json()["content"]
    db_ = client.get("/me/digest", headers=auth(b)).json()["content"]
    assert [t["name"] for t in da["tracks"]] == ["AI Product Manager"]
    assert [j["title"] for t in db_["tracks"] for j in t["jobs"]] == ["Software Engineer"]
    mail = next(r for r in fakes.requests if r.url.host == "api.brevo.com")
    assert b"b@example.com" in mail.content and b"Software Engineer" in mail.content


def test_settings_and_test_push(migrated_db: str, users) -> None:
    """T4.6 (server part): a test notification reaches each subscribed device."""
    a, b = users
    client, fakes = make_client(migrated_db)
    s = client.get("/me/settings", headers=auth(a)).json()
    assert (s["digest_hour"], s["timezone"], s["push_devices"]) == (7, "Asia/Kolkata", 0)
    assert s["is_owner"] is True and s["email_available"] is False
    assert client.get("/me/settings", headers=auth(b)).json()["is_owner"] is False
    bad = client.put("/me/settings", json={**s, "timezone": "Mars/Base"}, headers=auth(a))
    assert bad.status_code == 422
    ok = client.put("/me/settings", json={**s, "digest_hour": 8}, headers=auth(a))
    assert ok.json()["digest_hour"] == 8

    assert client.post("/me/push/test", headers=auth(a)).status_code == 400
    evil = {**phone_subscription(), "endpoint": "https://evil.example/x"}
    assert client.post("/me/push/subscribe", json=evil, headers=auth(a)).status_code == 422
    sub = phone_subscription()
    client.post("/me/push/subscribe", json=sub, headers=auth(a))
    assert client.post("/me/push/test", headers=auth(a)).json()["sent"] == 1
    key = client.get("/push/public-key").json()["key"]
    assert len(key) == 87 and client.get("/push/public-key").json()["key"] == key
    client.post("/me/push/unsubscribe", json={"endpoint": sub["endpoint"]}, headers=auth(a))
    assert client.get("/me/settings", headers=auth(a)).json()["push_devices"] == 0


def test_invite_only_signup(migrated_db: str, users) -> None:
    """T4.7: refused without a valid invite; allowed with one; refused when full."""
    owner, friend = users
    client, fakes = make_client(migrated_db, max_users=3)
    body = {"email": "new@example.com", "password": "long-password-1"}
    assert client.post("/signup", json=body).status_code == 422  # no code
    r = client.post("/signup", json={**body, "invite_code": "NOPE1234"})
    assert r.status_code == 403 and "invite code" in r.json()["detail"]

    assert client.post("/me/invites", json={}, headers=auth(friend)).status_code == 403
    code = client.post("/me/invites", json={"note": "Priya"}, headers=auth(owner)).json()["code"]
    code2 = client.post("/me/invites", json={}, headers=auth(owner)).json()["code"]
    r = client.post("/signup", json={**body, "invite_code": code.lower()})
    assert r.status_code == 201, r.text
    admin = next(r for r in fakes.requests if r.url.path == "/auth/v1/admin/users")
    assert admin.headers["apikey"] == "sb_secret_test"
    again = client.post("/signup", json={**body, "email": "x@example.com", "invite_code": code})
    assert again.status_code == 403  # a code works once

    full = client.post("/signup", json={**body, "email": "z@example.com", "invite_code": code2})
    assert full.status_code == 403 and "full" in full.json()["detail"]  # 4th of 3
    listed = client.get("/me/invites", headers=auth(owner)).json()
    assert listed["users"] == 3 and listed["max_users"] == 3
    assert {i["code"]: i["used"] for i in listed["invites"]} == {code: True, code2: False}
    assert client.delete(f"/me/invites/{code}", headers=auth(owner)).status_code == 404
    assert client.delete(f"/me/invites/{code2}", headers=auth(owner)).status_code == 204

    closed, _ = make_client(migrated_db, supabase_secret_key=None)
    r = closed.post("/signup", json={**body, "invite_code": code2})
    assert r.status_code == 503
