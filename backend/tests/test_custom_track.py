"""T1.8: a custom track drafted from pasted job descriptions uses only their wording."""

import pytest

from app.ai.llm import LLMRouter
from app.tracks.custom import CustomTrackError, CustomTrackRequest, draft_custom_track
from tests.fakes import FakeProvider, failing

JD1 = (
    "We are hiring a Customer Success Manager for our B2B SaaS platform. You will own "
    "onboarding for mid-market accounts, run quarterly business reviews, track churn and "
    "net revenue retention in Salesforce and Gainsight, and partner with product on feature "
    "requests. 1-3 years in customer success or account management preferred."
)
JD2 = (
    "Customer Success Associate needed in Bangalore. Responsibilities include onboarding new "
    "customers, reducing churn, maintaining health scores in Gainsight, writing help-centre "
    "articles and escalating issues to support. Strong communication and Excel skills; SQL is "
    "a plus. Experience with SaaS products and renewals is desirable for this role."
)


def reply() -> dict:
    return {
        "name": "whatever",
        "title_synonyms": [
            "Customer Success Manager",
            "Customer Success Associate",
            "Chief Revenue Officer",
        ],
        "keywords": ["onboarding", "churn", "Gainsight", "Salesforce", "SQL", "Kubernetes"],
        "fit_rubric": ["Customer empathy", "Retention impact", "Communication", "Tools"],
        "learning_topics": ["Churn analysis"],
        "post_pillars": ["Customer stories"],
        "interview_topics": ["Handling escalations"],
    }


def req(*jds: str) -> CustomTrackRequest:
    return CustomTrackRequest(name="Customer Success", job_descriptions=list(jds))


def test_t1_8_fields_filled_and_grounded_in_pasted_text() -> None:
    provider = FakeProvider(reply=reply(), personal_data_ok=False)  # JDs aren't personal
    track = draft_custom_track(req(JD1, JD2), LLMRouter([provider]))
    assert track.name == "Customer Success"
    assert track.title_synonyms == [
        "Customer Success",
        "Customer Success Manager",
        "Customer Success Associate",
    ]
    assert "Kubernetes" not in track.keywords
    assert set(track.keywords) == {"onboarding", "churn", "Gainsight", "Salesforce", "SQL"}
    assert track.fit_rubric and track.interview_topics


def test_needs_two_descriptions() -> None:
    with pytest.raises(ValueError):
        req(JD1)


def test_short_description_rejected() -> None:
    with pytest.raises(CustomTrackError, match="200 characters"):
        draft_custom_track(req(JD1, "too short"), LLMRouter([FakeProvider(reply=reply())]))


def test_no_ai_configured() -> None:
    with pytest.raises(CustomTrackError, match="isn't set up"):
        draft_custom_track(req(JD1, JD2), LLMRouter([]))


def test_ai_failure_gives_friendly_error() -> None:
    with pytest.raises(CustomTrackError, match="couldn't draft"):
        draft_custom_track(req(JD1, JD2), LLMRouter([failing()]))


def test_no_grounded_keywords_is_an_error() -> None:
    bad = reply() | {"keywords": ["Kubernetes", "Rust"]}
    with pytest.raises(CustomTrackError, match="enough skills"):
        draft_custom_track(req(JD1, JD2), LLMRouter([FakeProvider(reply=bad)]))
