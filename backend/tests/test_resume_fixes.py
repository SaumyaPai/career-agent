"""Fixes after first real use: links behind clickable text, and education always found."""

import pytest

from app.ai.llm import LLMRouter
from app.profile.extract import extract_profile, heuristic_education
from app.resume.parser import clean_links, parse_resume
from app.studio.ats import score
from app.studio.schema import content_from_profile
from tests.fakes import FakeProvider
from tests.fixtures import sample_resume as s

LINKEDIN = "linkedin.com/in/asha-rao-example"


@pytest.mark.parametrize("make", [s.as_pdf_with_link_text, s.as_docx_with_link_text])
def test_links_behind_clickable_text_are_read(make) -> None:
    parsed = parse_resume(make())
    assert LINKEDIN in parsed.layout["links"]
    assert all(not link.startswith("mailto") for link in parsed.layout["links"])
    profile, _ = extract_profile(parsed, LLMRouter([]))
    content = content_from_profile(profile.model_dump(), parsed.raw_text, parsed.layout["links"])
    assert content.contact.links[0] == LINKEDIN
    result = score(content, [], "none")
    assert next(c for c in result["checks"] if c["id"] == "linkedin")["status"] == "pass"


def test_clean_links() -> None:
    assert clean_links(
        [
            "https://www.linkedin.com/in/x/",
            "http://linkedin.com/in/x",
            "mailto:a@b.com",
            "",
            "https://github.com/x",
        ]
    ) == ["linkedin.com/in/x", "github.com/x"]


def test_rules_profile_now_has_education_and_projects() -> None:
    profile, how = extract_profile(parse_resume(s.as_pdf()), LLMRouter([]))
    assert how == "rules"
    assert [(e.degree, e.institution, e.end) for e in profile.education] == [
        ("B.Tech", "Example Institute of Technology", "2025")
    ]
    assert profile.projects[0].name == "Resume Helper"
    assert profile.projects[0].bullets


def test_ai_reply_with_blank_college_is_kept_not_thrown_away() -> None:
    reply = {
        "full_name": "Asha Rao",
        "skills": ["SQL"],
        "experience": [{"title": "Product Analyst", "company": "Northwind Retail", "bullets": []}],
        "projects": [],
        "education": [
            # Expanded name and a city added: still the same college.
            {
                "degree": "Bachelor of Technology",
                "institution": "Example Institute of Technology, Bengaluru",
                "end": 2025,
            },
            {"degree": "Class XII", "institution": None},
        ],
    }
    profile, how = extract_profile(parse_resume(s.as_pdf()), LLMRouter([FakeProvider(reply=reply)]))
    assert how == "ai"
    assert profile.education[0].end == "2025"
    assert "Example Institute" in profile.education[0].institution
    assert profile.projects and profile.projects[0].name == "Resume Helper"  # filled by rules


def test_ai_that_misses_education_is_filled_from_rules() -> None:
    reply = {"full_name": "Asha Rao", "skills": [], "experience": [], "education": []}
    profile, _ = extract_profile(parse_resume(s.as_pdf()), LLMRouter([FakeProvider(reply=reply)]))
    assert profile.education[0].institution == "Example Institute of Technology"


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (
            [
                "Example Institute of Technology, Bangalore",
                "B.Tech in Computer Science | CGPA: 8.4/10 | Aug 2021 – May 2025",
            ],
            (
                "B.Tech",
                "Example Institute of Technology",
                "Computer Science",
                "Aug 2021",
                "May 2025",
                "CGPA: 8.4/10",
            ),
        ),
        (
            ["Bachelor of Engineering (Electronics) — XYZ University  2020–2024  7.9 CGPA"],
            (
                "Bachelor of Engineering",
                "XYZ University",
                "Electronics",
                "2020",
                "2024",
                "7.9 CGPA",
            ),
        ),
        (
            ["NMIMS Mumbai", "MBA (Marketing)", "2023 - Present"],
            ("MBA", "NMIMS Mumbai", "Marketing", "2023", "Present", None),
        ),
    ],
)
def test_education_formats(lines: list[str], expected: tuple) -> None:
    e = heuristic_education(lines)[0]
    assert (e.degree, e.institution, e.field, e.start, e.end, e.score) == expected


def test_education_heading_variants() -> None:
    text = s.as_text().replace("EDUCATION", "ACADEMIC QUALIFICATIONS")
    from app.resume.parser import split_sections

    assert "education" in split_sections(text)
