"""Resume studio API: versions (T2.7 end to end), score, rewrite, diff and export."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.ai.llm import LLMRouter
from app.resume.parser import parse_resume
from tests.fakes import FakeProvider
from tests.fixtures import sample_resume
from tests.test_api import auth, make_client

pytestmark = pytest.mark.db
BASE = "/me/resume-versions"
BULLETS = [
    "Built 12 SQL dashboards that cut weekly reporting time by 6 hours.",
    "Automated invoice checks in Python for 40 vendors, removing manual errors.",
]


def upload(client: TestClient, user: uuid.UUID, two_column: bool = False) -> None:
    data = sample_resume.as_two_column_pdf() if two_column else sample_resume.as_pdf()
    files = {"file": ("resume.pdf", data, "application/pdf")}
    assert client.post("/me/resume", files=files, headers=auth(user)).status_code == 201


def test_studio_routes_need_login() -> None:
    client = make_client(None)
    vid = uuid.uuid4()
    for method, path in [
        ("get", BASE),
        ("post", BASE),
        ("get", f"{BASE}/{vid}"),
        ("put", f"{BASE}/{vid}"),
        ("delete", f"{BASE}/{vid}"),
        ("post", f"{BASE}/{vid}/score"),
        ("post", f"{BASE}/{vid}/rewrite"),
        ("get", f"{BASE}/{vid}/diff"),
        ("get", f"{BASE}/{vid}/export"),
    ]:
        assert getattr(client, method)(path).status_code == 401, (method, path)


def test_versions_add_project_and_diff(migrated_db: str, users) -> None:
    a, b = users
    client = make_client(migrated_db)
    # From the profile needs an upload first.
    r = client.post(BASE, json={"name": "Main", "source": "profile"}, headers=auth(a))
    assert r.status_code == 400 and "Upload" in r.json()["detail"]
    upload(client, a)

    main = client.post(BASE, json={"name": "Main", "source": "profile"}, headers=auth(a)).json()
    content = main["content"]
    assert content["contact"]["email"] == sample_resume.EMAIL
    assert content["experience"][0]["bullets"]
    assert "A/B Testing" in content["skills"]

    tailored = client.post(
        BASE,
        json={"name": "Razorpay APM", "source": "copy", "copy_from": main["id"]},
        headers=auth(a),
    ).json()
    assert tailored["parent_id"] == main["id"]
    assert client.get(f"{BASE}/{tailored['id']}/diff", headers=auth(a)).json()["changes"] == []

    # T2.7: add a project with the form, and the diff shows just that.
    new_content = {**tailored["content"]}
    new_content["projects"] = [
        *new_content["projects"],
        {"name": "Invoice Bot", "tech": ["Python"], "bullets": ["Automated invoice checks."]},
    ]
    r = client.put(f"{BASE}/{tailored['id']}", json={"content": new_content}, headers=auth(a))
    assert r.status_code == 200, r.text
    d = client.get(f"{BASE}/{tailored['id']}/diff", headers=auth(a)).json()
    assert d["against"]["name"] == "Main"
    assert [(c["section"], c["kind"], c["label"]) for c in d["changes"]] == [
        ("projects", "added", "Invoice Bot")
    ]

    listed = client.get(BASE, headers=auth(a)).json()
    assert [v["name"] for v in listed] == ["Razorpay APM", "Main"]
    assert "content" not in listed[0]

    # Other people can't see, change, export or delete it.
    for method in ("get", "delete"):
        assert getattr(client, method)(f"{BASE}/{main['id']}", headers=auth(b)).status_code == 404
    assert (
        client.put(f"{BASE}/{main['id']}", json={"name": "x"}, headers=auth(b)).status_code == 404
    )
    assert client.get(f"{BASE}/{main['id']}/export", headers=auth(b)).status_code == 404
    assert client.get(BASE, headers=auth(b)).json() == []

    # Deleting the parent keeps the copy; it just has nothing to compare with.
    assert client.delete(f"{BASE}/{main['id']}", headers=auth(a)).status_code == 204
    d = client.get(f"{BASE}/{tailored['id']}/diff", headers=auth(a)).json()
    assert d == {"against": None, "changes": []}


def test_score_uses_job_then_track_and_shows_file_checks(migrated_db: str, users) -> None:
    a, _ = users
    client = make_client(migrated_db)
    upload(client, a)
    v = client.post(BASE, json={"name": "Main", "source": "profile"}, headers=auth(a)).json()

    none = client.post(f"{BASE}/{v['id']}/score", headers=auth(a)).json()
    assert none["keywords"]["source"] == "none"
    assert all(c["status"] == "pass" for c in none["file_checks"])
    upload(client, a, two_column=True)  # file checks follow the latest upload
    again = client.post(f"{BASE}/{v['id']}/score", headers=auth(a)).json()
    assert {c["id"]: c["status"] for c in again["file_checks"]}["two_column"] == "fail"

    track = client.post("/me/tracks", json={"preset_slug": "ai-pm"}, headers=auth(a))
    assert track.status_code == 201, track.text
    by_track = client.post(f"{BASE}/{v['id']}/score", headers=auth(a)).json()
    assert by_track["keywords"]["source"] == "track"
    assert by_track["keywords"]["found"]

    jd = {"job_description": "Need SQL, SQL, A/B testing and Jira. Bonus: LLMs."}
    by_job = client.post(f"{BASE}/{v['id']}/score", json=jd, headers=auth(a)).json()
    assert by_job["keywords"]["source"] == "job"
    assert by_job == client.post(f"{BASE}/{v['id']}/score", json=jd, headers=auth(a)).json()
    assert "Jira" in by_job["keywords"]["missing"]


def test_rewrite_and_export(migrated_db: str, users) -> None:
    a, _ = users
    fake = FakeProvider(
        reply={
            "rewrites": [
                {
                    "key": "x",
                    "text": "Automated weekly invoice checks for [number] "
                    "vendors, saving finance hours.",
                    "reason": "impact",
                }
            ]
        }
    )
    client = make_client(migrated_db, llm=LLMRouter([fake]))
    r = client.post(BASE, json={"name": "Blank", "source": "blank"}, headers=auth(a))
    vid = r.json()["id"]
    body = {"bullets": [{"key": "x", "text": "Automated invoice checks for vendors"}]}
    out = client.post(f"{BASE}/{vid}/rewrite", json=body, headers=auth(a)).json()
    assert out["rewrites"][0]["suggestion"].startswith("Automated weekly")

    no_ai = make_client(migrated_db)
    r = no_ai.post(f"{BASE}/{vid}/rewrite", json=body, headers=auth(a))
    assert r.status_code == 400 and "Groq" in r.json()["detail"]

    content = {
        "contact": {"full_name": "Asha Rao"},
        "summary": "Analyst who builds reporting and automation for operations teams.",
        "experience": [{"title": "Analyst", "company": "Northwind", "bullets": BULLETS}],
        "skills": ["SQL", "Python", "Excel", "Process automation", "Stakeholder management"],
    }
    r = client.put(f"{BASE}/{vid}", json={"content": content, "name": "Ops"}, headers=auth(a))
    assert r.status_code == 200, r.text
    pdf = client.get(f"{BASE}/{vid}/export?format=pdf", headers=auth(a))
    assert pdf.headers["content-type"] == "application/pdf"
    assert 'filename="Asha Rao - Ops.pdf"' in pdf.headers["content-disposition"]
    assert parse_resume(pdf.content).bullets("experience") == BULLETS
    docx = client.get(f"{BASE}/{vid}/export?format=docx", headers=auth(a))
    assert parse_resume(docx.content).bullets("experience") == BULLETS
    assert client.get(f"{BASE}/{vid}/export?format=txt", headers=auth(a)).status_code == 422


def test_version_limit_and_bad_track(migrated_db: str, users, monkeypatch) -> None:
    a, _ = users
    client = make_client(migrated_db)
    monkeypatch.setattr("app.api.studio.MAX_VERSIONS", 2)
    for i in range(2):
        r = client.post(BASE, json={"name": f"V{i}", "source": "blank"}, headers=auth(a))
        assert r.status_code == 201
    r = client.post(BASE, json={"name": "V3", "source": "blank"}, headers=auth(a))
    assert r.status_code == 409 and "up to 2" in r.json()["detail"]
    vid = client.get(BASE, headers=auth(a)).json()[0]["id"]
    bad = {"track_id": str(uuid.uuid4())}
    assert client.put(f"{BASE}/{vid}", json=bad, headers=auth(a)).status_code == 404
    r = client.post(BASE, json={"name": "c", "source": "copy"}, headers=auth(a))
    assert r.status_code in (400, 409)
