"""T2.4: AI rewrites never add a number, company or tool that isn't in the original."""

import pytest

from app.ai.llm import LLMRouter
from app.studio.rewrite import (
    BulletIn,
    RewriteError,
    RewriteRequest,
    invented_facts,
    rewrite_bullets,
)
from tests.fakes import FakeProvider, failing
from tests.fixtures import sample_resume as s

ORIGINALS = [b[2:] for _, body in s.SECTIONS for b in body if b.startswith("- ")]


def req() -> RewriteRequest:
    return RewriteRequest(bullets=[BulletIn(key=f"b{i}", text=t) for i, t in enumerate(ORIGINALS)])


def test_every_sample_bullet_rewrite_is_grounded() -> None:
    # The fake AI tries to sneak in facts on some bullets.
    sneaky = {
        "b0": "Built a SQL dashboard in Tableau tracking checkout drop-off, cutting analysis 40%.",
        "b1": "Ran 9 A/B tests on the cart page, lifting conversion 3%.",
        "b2": "Wrote PRDs for a returns automation tool used by 200 agents at Flipkart.",
        "b3": "Analysed cohort retention in Python and Excel, informing [number] roadmap calls.",
        "b4": "Built an LLM tool rewriting resume bullets, evaluated on 50 samples.",
    }
    fake = FakeProvider(
        reply={"rewrites": [{"key": k, "text": v, "reason": "clearer"} for k, v in sneaky.items()]}
    )
    out = rewrite_bullets(req(), LLMRouter([fake]), ["SQL", "A/B testing"])
    by_key = {r["key"]: r for r in out}
    assert by_key["b0"]["suggestion"] is None and "Tableau" in by_key["b0"]["reason"]
    assert by_key["b1"]["suggestion"] is None and "9" in by_key["b1"]["reason"]
    assert by_key["b2"]["suggestion"] is None and "Flipkart" in by_key["b2"]["reason"]
    assert by_key["b3"]["suggestion"].endswith("[number] roadmap calls.")
    assert by_key["b4"]["suggestion"] == sneaky["b4"]
    for r in out:
        if r["suggestion"]:
            assert invented_facts(r["original"], r["suggestion"]) == []
    # Personal data: the request went to a provider allowed to see it.
    assert "SQL, A/B testing" in fake.calls[0][1]


def test_only_personal_data_providers_are_asked() -> None:
    gemini_like = FakeProvider(reply={"rewrites": []}, personal_data_ok=False)
    with pytest.raises(RewriteError, match="Groq"):
        rewrite_bullets(req(), LLMRouter([gemini_like]))
    assert gemini_like.calls == []


def test_ai_failure_is_friendly() -> None:
    with pytest.raises(RewriteError, match="Try again"):
        rewrite_bullets(req(), LLMRouter([failing()]))


def test_unchanged_long_and_missing_rewrites() -> None:
    fake = FakeProvider(
        reply={
            "rewrites": [
                {"key": "b0", "text": ORIGINALS[0]},
                {"key": "b1", "text": " ".join(["word"] * 45)},
            ]
        }
    )
    out = rewrite_bullets(req(), LLMRouter([fake]))
    assert [r["suggestion"] for r in out] == [None] * len(ORIGINALS)
    assert out[1]["reason"].startswith("The suggestion was too long")
    assert out[2]["reason"] == "No better wording found."


@pytest.mark.parametrize(
    ("original", "suggestion", "invented"),
    [
        ("Cut costs 12%", "Reduced costs by 12%", []),
        ("Cut costs 12%", "Reduced costs by 15%", ["15"]),
        ("Grew users to 1,200", "Grew users to 1200", []),
        ("Built dashboards", "Built Looker dashboards", ["Looker"]),
        ("Led sprint planning", "Led sprint planning in Jira", ["Jira"]),
        ("Worked with sales", "Partnered with Sales at HubSpot", ["HubSpot"]),
        ("Ran surveys", "Ran surveys of [number] users", []),
    ],
)
def test_invented_facts(original: str, suggestion: str, invented: list[str]) -> None:
    assert invented_facts(original, suggestion) == invented
