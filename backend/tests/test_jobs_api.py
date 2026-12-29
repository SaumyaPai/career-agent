"""Jobs, tracker and watchlist API with a real database and recorded job-board replies:
refresh and filters (T3.5), tracker (T3.10), add your own job (T3.11), tailor (T3.12)."""

import copy
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx2 as httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.ai.llm import LLMRouter
from app.auth import TokenVerifier
from app.config import Settings
from app.main import create_app
from tests.fakes import FakeProvider
from tests.test_api import ISSUER, KEY, auth
from tests.test_api import make_client as login_client
from tests.test_studio_api import upload

pytestmark = pytest.mark.db
FIX = Path(__file__).parent / "fixtures" / "jobs"
RECENT = (datetime.now(UTC) - timedelta(days=1)).isoformat()


def board_reply(request: httpx.Request) -> httpx.Response:
    """Fake job boards: one AI PM job in Bangalore, one senior PM in Mumbai, one SDE in Pune,
    one US-only job; Lever is down."""
    host = request.url.host
    if "lever" in host:
        return httpx.Response(503)
    if "adzuna" in host:
        data = json.loads((FIX / "adzuna.json").read_text())
        for r in data["results"]:
            r["created"] = RECENT
        return httpx.Response(200, json=data)
    if "greenhouse" in host and request.url.path.startswith(
        ("/v1/boards/okta/", "/v1/boards/contoso/")
    ):
        job = {"id": 1, "absolute_url": "https://boards.greenhouse.io/x/jobs/1",
               "updated_at": RECENT, "first_published": RECENT}  # fmt: skip
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {**job, "id": 1, "title": "AI Product Manager",
                     "location": {"name": "Bengaluru"},
                     "content": "&lt;p&gt;Own LLM features. 0-2 years. SQL, PRD, A/B testing. "
                     "B2B SaaS.&lt;/p&gt;"},
                    {**job, "id": 2, "title": "Software Engineer", "location": {"name": "Pune"},
                     "content": "Python, Java, REST APIs. 1-3 years."},
                    {**job, "id": 3, "title": "Product Manager",
                     "location": {"name": "Remote - US"},
                     "content": "US only. 2+ years."},
                ]
            },
        )  # fmt: skip
    return httpx.Response(200, json={"jobs": []})


def make_client(database_url: str, llm: LLMRouter | None = None, adzuna: bool = True):
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        supabase_url="https://example.supabase.co",
        groq_api_key=None,
        gemini_api_key=None,
        adzuna_app_id="test-id" if adzuna else None,
        adzuna_app_key="test-key" if adzuna else None,
    )
    verifier = TokenVerifier(issuer=ISSUER, key_for_token=lambda _t: KEY.public_key())
    app = create_app(
        settings,
        verifier=verifier,
        llm=llm or LLMRouter([]),
        http_client=lambda: httpx.Client(transport=httpx.MockTransport(board_reply)),
    )
    return TestClient(app)


def add_track(client: TestClient, user: uuid.UUID, slug: str, **prefs) -> dict:
    body = {"preset_slug": slug, "cities": ["Bangalore", "Mumbai", "Hyderabad"],
            "industries": ["SaaS"], **prefs}  # fmt: skip
    r = client.post("/me/tracks", json=body, headers=auth(user))
    assert r.status_code == 201, r.text
    return r.json()


def allow_refresh(db_url: str, user: uuid.UUID) -> None:
    """Moves past refreshes back in time, so the 10-minute gap doesn't block a test."""
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(
            "update public.job_runs set started_at = started_at - interval '1 hour' "
            "where user_id = %s",
            (user,),
        )


def test_job_routes_need_login() -> None:
    client = login_client(None)
    some = uuid.uuid4()
    for method, path in [
        ("get", "/me/jobs"), ("post", "/me/jobs/refresh"), ("get", f"/me/jobs/{some}"),
        ("post", "/me/jobs/manual"), ("post", f"/me/jobs/{some}/tailor"),
        ("get", "/me/jobs/linkedin-links"), ("get", "/me/watchlist"), ("post", "/me/watchlist"),
        ("get", "/me/applications"), ("post", "/me/applications"),
        ("patch", f"/me/applications/{some}"), ("delete", f"/me/applications/{some}"),
    ]:  # fmt: skip
        assert getattr(client, method)(path).status_code == 401, (method, path)


def test_refresh_filters_and_sorting(migrated_db: str, users) -> None:
    a, b = users
    client = make_client(migrated_db)
    h = auth(a)
    r = client.post("/me/jobs/refresh", headers=h)
    assert r.status_code == 409 and "track" in r.json()["detail"]

    pm = add_track(client, a, "ai-pm")
    sde = add_track(client, a, "sde", cities=["Pune"], remote_ok=False)
    stats = client.post("/me/jobs/refresh", headers=h).json()
    assert stats["sources"]["adzuna"]["calls"] > 0
    assert stats["sources"]["greenhouse"]["errors"] == []
    assert stats["sources"]["lever"]["errors"]  # Lever down: logged, others kept (T3.9)
    assert stats["new"] >= 3

    again = client.post("/me/jobs/refresh", headers=h)
    assert again.status_code == 409 and "min" in again.json()["detail"]

    data = client.get("/me/jobs", headers=h).json()
    jobs = data["jobs"]
    titles = [j["title"] for j in jobs]
    # Seen on Adzuna and the career page: listed once.
    assert titles.count("AI Product Manager") == 1
    assert "Associate Product Manager - AI" in titles
    assert "Product Manager" not in titles  # US-only remote job dropped
    fits = [j["fit"] for j in jobs]
    assert fits == sorted(fits, reverse=True)  # T3.5: best fit first
    assert data["last_run"]["stats"]["new"] == stats["new"]

    senior = next(j for j in jobs if j["title"] == "Senior Product Manager")
    entry = next(j for j in jobs if j["title"] == "Associate Product Manager - AI")
    assert entry["fit"] > senior["fit"]
    assert entry["track_name"] == pm["name"]

    # Filters.
    sde_jobs = client.get("/me/jobs", params={"track_id": sde["id"]}, headers=h).json()["jobs"]
    assert [j["title"] for j in sde_jobs] == ["Software Engineer"]
    mumbai = client.get("/me/jobs", params={"city": "Mumbai"}, headers=h).json()["jobs"]
    assert {j["city"] for j in mumbai} == {"Mumbai"}
    high = client.get("/me/jobs", params={"min_fit": 60}, headers=h).json()["jobs"]
    assert all(j["fit"] >= 60 for j in high) and len(high) < len(jobs)
    by_company = client.get("/me/jobs", params={"company": "northwind"}, headers=h).json()
    assert {j["company"] for j in by_company["jobs"]} == {"Northwind Labs Pvt Ltd"}

    # Detail, hide.
    detail = client.get(f"/me/jobs/{entry['id']}", headers=h).json()
    assert detail["job"]["description"] and detail["matches"][0]["reasons"]
    assert "fingerprint" not in detail["job"]
    assert client.post(f"/me/jobs/{entry['id']}/hide", json={}, headers=h).status_code == 200
    ids = [j["id"] for j in client.get("/me/jobs", headers=h).json()["jobs"]]
    assert entry["id"] not in ids

    # Someone else sees none of it, even with the id.
    assert client.get("/me/jobs", headers=auth(b)).json()["jobs"] == []
    assert client.get(f"/me/jobs/{entry['id']}", headers=auth(b)).status_code == 404

    links = client.get("/me/jobs/linkedin-links", headers=h).json()
    assert {t["track_name"] for t in links} == {pm["name"], sde["name"]}


def test_ai_scores_the_best_new_jobs(migrated_db: str, users) -> None:
    a, _ = users
    provider = FakeProvider(reply={"score": 88, "reasons": ["Strong LLM fit"], "gaps": []},
                            personal_data_ok=False)  # fmt: skip
    client = make_client(migrated_db, llm=LLMRouter([provider]))
    add_track(client, a, "ai-pm")
    upload(client, a)
    stats = client.post("/me/jobs/refresh", headers=auth(a)).json()
    assert stats["ai_scored"] >= 1
    jobs = client.get("/me/jobs", headers=auth(a)).json()["jobs"]
    assert jobs[0]["fit"] == 88 and jobs[0]["reasons"] == ["Strong LLM fit"]
    for _, sent in provider.calls:  # only the anonymised summary goes with the job
        assert "asha" not in sent.lower() and "@" not in sent


def test_tracker_flow(migrated_db: str, users) -> None:
    """T3.10: save a job, move it through statuses; it persists."""
    a, b = users
    client = make_client(migrated_db)
    h = auth(a)
    add_track(client, a, "ai-pm")
    client.post("/me/jobs/refresh", headers=h)
    job = client.get("/me/jobs", headers=h).json()["jobs"][0]

    r = client.post("/me/applications", json={"job_id": job["id"]}, headers=h)
    assert r.status_code == 201, r.text
    app_id = r.json()["id"]
    assert r.json()["status"] == "saved"
    dup = client.post("/me/applications", json={"job_id": job["id"]}, headers=h)
    assert dup.status_code == 409

    r = client.patch(f"/me/applications/{app_id}",
                     json={"status": "applied", "notes": "Applied via careers page",
                           "follow_up": "2027-01-05"}, headers=h)  # fmt: skip
    assert r.status_code == 200 and r.json()["applied_at"]
    client.patch(f"/me/applications/{app_id}", json={"status": "interview"}, headers=h)

    items = client.get("/me/applications", headers=h).json()
    assert len(items) == 1
    item = items[0]
    assert (item["status"], item["notes"], item["follow_up"]) == (
        "interview", "Applied via careers page", "2027-01-05")  # fmt: skip
    assert item["title"] == job["title"]
    listed = client.get("/me/jobs", headers=h).json()["jobs"]
    assert next(j for j in listed if j["id"] == job["id"])["application_status"] == "interview"

    bad = client.patch(f"/me/applications/{app_id}", json={"status": "ghosted"}, headers=h)
    assert bad.status_code == 422
    assert client.get("/me/applications", headers=auth(b)).json() == []
    assert client.patch(f"/me/applications/{app_id}", json={"status": "offer"},
                        headers=auth(b)).status_code == 404  # fmt: skip
    assert client.post("/me/applications", json={"job_id": job["id"]},
                       headers=auth(b)).status_code == 404  # fmt: skip
    assert client.delete(f"/me/applications/{app_id}", headers=h).status_code == 204
    assert client.get("/me/applications", headers=h).json() == []


MANUAL = {
    "title": "Product Manager, AI Platform",
    "company": "Tailspin",
    "location": "Bangalore",
    "url": "https://www.linkedin.com/jobs/view/999",
    "description": "Own our AI assistant. 1-2 years of product experience. Write PRDs, "
    "run A/B tests, work with SQL and LLM evals. B2B SaaS.",
}


def test_add_your_own_job_and_tailor(migrated_db: str, users) -> None:
    """T3.11: a job pasted in (or read from screenshots) gets a fit check and can be saved.
    T3.12: Tailor makes a resume version with the job filled in."""
    a, b = users
    client = make_client(migrated_db, adzuna=False)
    h = auth(a)
    assert client.post("/me/jobs/manual", json=MANUAL, headers=h).status_code == 400
    add_track(client, a, "ai-pm")
    bad = client.post("/me/jobs/manual", json={**MANUAL, "url": "linkedin.com/x"}, headers=h)
    assert bad.status_code == 422
    short = client.post("/me/jobs/manual", json={**MANUAL, "description": "Too short"}, headers=h)
    assert short.status_code == 422

    r = client.post("/me/jobs/manual", json=MANUAL, headers=h)
    assert r.status_code == 201, r.text
    detail = r.json()
    job_id = detail["job"]["id"]
    assert detail["job"]["city"] == "Bangalore"
    assert detail["matches"][0]["fit"] > 50 and detail["matches"][0]["reasons"]
    assert detail["application"] is None
    assert [s["source"] for s in detail["job"]["sources"]] == ["manual"]

    saved = client.post("/me/applications", json={"job_id": job_id}, headers=h).json()

    # Tailor before any resume: needs an upload.
    assert client.post(f"/me/jobs/{job_id}/tailor", json={}, headers=h).status_code == 400
    upload(client, a)
    main = client.post("/me/resume-versions", json={"name": "Main", "source": "profile"},
                       headers=h).json()  # fmt: skip
    r = client.post(f"/me/jobs/{job_id}/tailor", json={}, headers=h)
    assert r.status_code == 201, r.text
    version = r.json()
    assert version["name"] == "Product Manager, AI Platform · Tailspin"
    assert version["parent_id"] == main["id"]
    assert version["job_description"].startswith("Own our AI assistant")
    assert version["content"] == main["content"]
    item = client.get(f"/me/applications/{saved['id']}", headers=h)
    assert item.status_code == 405  # no single-item route; the list carries it
    tracked = client.get("/me/applications", headers=h).json()[0]
    assert tracked["resume_version_id"] == version["id"]

    assert client.post(f"/me/jobs/{job_id}/tailor", json={}, headers=auth(b)).status_code == 404


def test_watchlist(migrated_db: str, users) -> None:
    a, b = users
    client = make_client(migrated_db, adzuna=False)
    h = auth(a)
    starter = client.get("/me/watchlist", headers=h).json()
    assert len(starter) >= 20 and {w["ats"] for w in starter} == {"greenhouse", "lever", "ashby"}

    r = client.post("/me/watchlist",
                    json={"company": "Contoso", "ats": "greenhouse", "slug": "contoso"},
                    headers=h)  # fmt: skip
    assert r.status_code == 201 and r.json()["open_jobs"] == 3
    down = client.post("/me/watchlist", json={"company": "Down", "ats": "lever", "slug": "down"},
                       headers=h)  # fmt: skip
    assert down.status_code == 400 and "Couldn't open" in down.json()["detail"]
    bad = client.post("/me/watchlist", json={"company": "X", "ats": "greenhouse", "slug": "a/b"},
                      headers=h)  # fmt: skip
    assert bad.status_code == 422
    dup = client.post("/me/watchlist",
                      json={"company": "Contoso", "ats": "greenhouse", "slug": "contoso"},
                      headers=h)  # fmt: skip
    assert dup.status_code == 409

    wid = r.json()["id"]
    off = client.patch(f"/me/watchlist/{wid}", json={"active": False}, headers=h)
    assert off.json()["active"] is False
    assert client.patch(f"/me/watchlist/{wid}", json={"active": True},
                        headers=auth(b)).status_code == 404  # fmt: skip
    assert client.delete(f"/me/watchlist/{wid}", headers=auth(b)).status_code == 404
    assert client.delete(f"/me/watchlist/{wid}", headers=h).status_code == 204

    # Removing every starter company doesn't bring them back.
    for w in client.get("/me/watchlist", headers=h).json():
        client.delete(f"/me/watchlist/{w['id']}", headers=h)
    assert client.get("/me/watchlist", headers=h).json() == []


def test_setup_check_shows_job_sources_without_values() -> None:
    settings = Settings(_env_file=None, adzuna_app_id="abc123", adzuna_app_key="secret-zz")
    body = TestClient(create_app(settings, verifier=None, llm=LLMRouter([]))).get("/health/setup")
    jobs = body.json()["jobs"]
    assert jobs["adzuna"] == "ok" and jobs["jsearch"] == "not set (optional)"
    assert "secret-zz" not in body.text and "abc123" not in body.text
    assert copy.deepcopy(jobs)  # plain JSON
