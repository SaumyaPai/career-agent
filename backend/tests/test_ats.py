"""T2.1–T2.3: ATS checks, deterministic scores, forgiving keyword matching."""

import pytest

from app.resume.parser import parse_resume
from app.studio.ats import file_checks, score
from app.studio.keywords import count, coverage, job_keywords, stems
from app.studio.schema import Contact, ResumeContent, contact_from_text
from tests.fixtures import sample_resume as s

GOOD = ResumeContent(
    contact=Contact(
        full_name="Asha Rao",
        email="asha.rao@example.com",
        phone="+91 90000 12345",
        links=["linkedin.com/in/asha-rao-example"],
    ),
    summary="Product analyst moving into AI product management.",
    experience=[
        {
            "title": "Product Analyst",
            "company": "Northwind Retail",
            "start": "Jul 2025",
            "end": "Present",
            "bullets": [
                "Built a SQL dashboard tracking checkout funnel drop-off, cutting analysis time "
                "by 40%.",
                "Ran 6 A/B tests on the cart page with design and engineering, lifting "
                "conversion 3%.",
                "Wrote PRDs for a returns automation tool used by 200 support agents.",
            ],
        }
    ],
    projects=[
        {
            "name": "Resume Helper",
            "tech": ["Python", "FastAPI"],
            "bullets": ["Built an LLM tool that rewrites resume bullets, evaluated on 50 samples."],
        }
    ],
    education=[{"degree": "B.Tech", "institution": "Example Institute", "end": "2025"}],
    skills=["SQL", "Python", "A/B Testing", "PRDs", "Figma", "User Research"],
)

TRACK = ["SQL", "A/B testing", "PRD", "LLM", "user research", "roadmap"]


def status(result: dict, check_id: str, key: str = "checks") -> str:
    return next(c["status"] for c in result[key] if c["id"] == check_id)


def test_strong_resume_scores_high() -> None:
    r = score(GOOD, TRACK, "track")
    assert r["score"] >= 85
    assert all(c["status"] == "pass" for c in r["checks"]), [
        c for c in r["checks"] if c["status"] != "pass"
    ]
    assert [k["keyword"] for k in r["keywords"]["found"]] == [
        "SQL",
        "A/B testing",
        "PRD",
        "LLM",
        "user research",
    ]
    assert r["keywords"]["missing"] == ["roadmap"]


def test_missing_contact_is_flagged() -> None:
    bare = GOOD.model_copy(update={"contact": Contact()})
    r = score(bare, TRACK, "track")
    assert status(r, "name") == status(r, "email") == status(r, "phone") == "fail"
    assert status(r, "linkedin") == "warn"
    assert r["score"] < score(GOOD, TRACK, "track")["score"]


def test_weak_bullets_are_flagged_with_examples() -> None:
    weak = GOOD.model_copy(deep=True)
    weak.experience[0].bullets = [
        "Responsible for dashboards",
        "I helped the team with various tasks [number]",
    ]
    weak.projects = []
    r = score(weak, TRACK, "track")
    for check_id in ("action_verbs", "numbers"):
        assert status(r, check_id) == "fail", check_id
    assert status(r, "bullet_length") == "warn"
    assert status(r, "placeholders") == "fail"
    assert status(r, "weak_phrases") == status(r, "pronouns") == "warn"
    action = next(c for c in r["checks"] if c["id"] == "action_verbs")
    assert "Responsible for dashboards" in action["items"]


def test_over_one_page_is_flagged() -> None:
    long = GOOD.model_copy(deep=True)
    long.experience = long.experience * 15
    long.projects = long.projects * 10
    r = score(long, TRACK, "track")
    assert status(r, "length") == "fail"


def test_no_bullets_and_no_keywords() -> None:
    r = score(ResumeContent(), [], "none")
    assert status(r, "bullets") == "fail"
    assert [c["id"] for c in r["categories"]] == ["content", "sections", "format"]
    assert 0 <= r["score"] < 40


def test_file_checks_from_layout() -> None:
    bad = file_checks({"pages": 3, "two_column": True, "tables": 1, "images": 2})
    got = {c["id"]: c["status"] for c in bad}
    assert got == {"two_column": "fail", "tables": "warn", "images": "warn", "pages": "fail"}
    good = file_checks(parse_resume(s.as_pdf()).layout)
    assert all(c["status"] == "pass" for c in good)
    two = file_checks(parse_resume(s.as_two_column_pdf()).layout)
    assert {c["id"]: c["status"] for c in two}["two_column"] == "fail"
    assert file_checks(None) == []


def test_same_resume_and_job_score_the_same_twice() -> None:
    job = (
        "Growth PM: SQL, A/B testing, funnel analysis, retention, Amplitude, "
        "stakeholder management."
    )
    keywords = job_keywords(job)
    first = score(GOOD, keywords, "job")
    for _ in range(3):
        assert score(GOOD, job_keywords(job), "job") == first


@pytest.mark.parametrize(
    ("keyword", "text", "n"),
    [
        ("A/B test", "Ran A/B testing and two A/B tests.", 2),
        ("a/b testing", "A/B Test results", 1),
        ("PRD", "Wrote PRDs and a PRD.", 2),
        ("LLM", "Built with large language models", 1),
        ("large language model", "LLMs in production", 1),
        ("cross-functional", "Led cross functional teams", 1),
        ("SQL", "MySQL databases", 0),
        ("analytics", "Product analytics and analytic dashboards", 2),
        ("user research", "Did user researching", 1),
    ],
)
def test_keyword_matching_forgives_case_and_plurals(keyword: str, text: str, n: int) -> None:
    assert count(keyword, stems(text)) == n


def test_coverage_counts() -> None:
    found, missing = coverage(["SQL", "Jira"], "SQL, sql and SQL queries")
    assert found == [{"keyword": "SQL", "count": 3}]
    assert missing == ["Jira"]


def test_job_keywords_most_mentioned_first() -> None:
    job = (
        "We need SQL. SQL every day. A/B testing experience and Jira. "
        "Bonus: LLMs and RAG pipelines. Work with stakeholders on the roadmap."
    )
    keywords = job_keywords(job)
    assert keywords[0] == "SQL"
    assert {"A/B testing", "Jira", "LLM", "RAG", "roadmap"} <= set(keywords)


def test_contact_from_uploaded_text() -> None:
    contact = contact_from_text(s.as_text(), "Asha Rao")
    assert contact.email == s.EMAIL
    assert contact.phone == s.PHONE
    assert contact.links == ["linkedin.com/in/asha-rao-example"]
