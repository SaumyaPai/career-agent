"""T1.4: profile extraction returns valid data, and every skill appears in the resume."""

import pytest

from app.ai.llm import LLMRouter
from app.profile.extract import extract_profile
from app.resume.parser import parse_resume
from tests.fakes import FakeProvider, failing
from tests.fixtures import sample_resume as sample


@pytest.fixture(scope="module")
def parsed():
    return parse_resume(sample.as_pdf())


def ai_reply() -> dict:
    return {
        "full_name": "Asha Rao",
        "headline": "Product Analyst",
        "years_experience": 1.5,
        "skills": ["SQL", "Python", "A/B Testing", "Kubernetes", "PRDs", "sql"],
        "experience": [
            {
                "title": "Product Analyst",
                "company": "Northwind Retail",
                "location": "Bengaluru",
                "start": "Jul 2025",
                "end": "Present",
                "bullets": [
                    # lightly reworded by the model: must snap back to the original
                    "Built a SQL dashboard tracking checkout funnel drop-off,"
                    " cutting analysis time 40%",
                    # invented: must be dropped
                    "Led a team of 15 engineers to launch a global app",
                ],
            },
            {"title": "CEO", "company": "Imaginary Corp", "bullets": []},
        ],
        "projects": [{"name": "Resume Helper", "tech": ["Python", "Rust"], "bullets": []}],
        "education": [
            {
                "degree": "B.Tech",
                "institution": "Example Institute of Technology",
                "field": "Computer Science",
            }
        ],
        "certifications": ["Product Management Certificate", "PMP"],
    }


def test_t1_4_ai_profile_is_grounded_in_resume(parsed) -> None:
    provider = FakeProvider(reply=ai_reply(), name="groq")
    profile, method = extract_profile(parsed, LLMRouter([provider]))
    assert method == "ai"
    assert profile.skills == ["SQL", "Python", "A/B Testing", "PRDs"]  # no Kubernetes, deduped
    text = parsed.raw_text.lower().replace(" ", "")
    for skill in profile.skills:
        assert skill.lower().replace(" ", "") in text
    assert [e.company for e in profile.experience] == ["Northwind Retail"]
    assert profile.experience[0].bullets == [
        "Built a SQL dashboard tracking checkout funnel drop-off, cutting analysis time by 40%."
    ]
    assert profile.projects[0].tech == ["Python"]
    assert profile.certifications == ["Product Management Certificate"]
    assert profile.years_experience == 1.5


def test_resume_text_sent_only_to_personal_data_providers(parsed) -> None:
    gemini = FakeProvider(reply=ai_reply(), name="gemini", personal_data_ok=False)
    profile, method = extract_profile(parsed, LLMRouter([gemini]))
    assert method == "rules"
    assert gemini.calls == []


def test_falls_back_to_rules_when_ai_fails(parsed) -> None:
    profile, method = extract_profile(parsed, LLMRouter([failing()]))
    assert method == "rules"
    assert "SQL" in profile.skills and "Figma" in profile.skills
    assert profile.full_name == "Asha Rao"
    assert profile.experience[0].company == "Northwind Retail"
    assert len(profile.experience[0].bullets) == 3


def test_invalid_ai_json_falls_back_to_rules(parsed) -> None:
    provider = FakeProvider(reply={"years_experience": "lots", "skills": "not a list"})
    _, method = extract_profile(parsed, LLMRouter([provider]))
    assert method == "rules"


def test_no_ai_configured_uses_rules(parsed) -> None:
    profile, method = extract_profile(parsed, LLMRouter([]))
    assert method == "rules" and profile.skills
