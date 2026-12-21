"""T1.5: the anonymised summary has no name, email, phone, URL or employer."""

from app.ai.llm import LLMRouter
from app.profile.anonymise import build_anonymised_summary, redact
from app.profile.extract import extract_profile
from app.profile.schema import EducationItem, ExperienceItem, Profile
from app.resume.parser import parse_resume
from tests.fixtures import sample_resume as sample


def risky_profile() -> Profile:
    return Profile(
        full_name="Asha Rao",
        years_experience=1.5,
        skills=["SQL", "asha.rao@example.com", "Python", "linkedin.com/in/asha", "+91 90000 12345"],
        experience=[
            ExperienceItem(
                title="Product Analyst at Northwind Retail",
                company="Northwind Retail",
                location="Bengaluru",
            )
        ],
        education=[
            EducationItem(
                degree="B.Tech",
                institution="Example Institute of Technology",
                field="Computer Science",
            )
        ],
    )


def test_t1_5_summary_has_no_personal_details() -> None:
    summary = build_anonymised_summary(risky_profile())
    lowered = summary.lower()
    for banned in [
        "asha",
        "rao",
        "example.com",
        "linkedin",
        "90000",
        "northwind",
        "example institute",
        "bengaluru",
        "@",
    ]:
        assert banned not in lowered, banned
    assert "SQL" in summary and "Python" in summary and "Product Analyst" in summary
    assert "1.5 years" in summary


def test_summary_from_real_pipeline_is_clean() -> None:
    profile, _ = extract_profile(parse_resume(sample.as_docx()), LLMRouter([]))
    summary = build_anonymised_summary(profile).lower()
    assert sample.NAME.split()[0].lower() not in summary
    assert sample.EMAIL not in summary
    for employer in sample.EMPLOYERS:
        assert employer.lower() not in summary


def test_redact_removes_contacts() -> None:
    out = redact("Mail a.b@x.io or call +91 98765 43210, see https://x.dev/me", [])
    assert "@" not in out and "98765" not in out and "x.dev" not in out
