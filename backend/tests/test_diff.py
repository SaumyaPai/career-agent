"""T2.7 (logic): changes against the version a copy came from."""

from app.studio.diff import diff
from app.studio.schema import ResumeContent
from tests.test_ats import GOOD


def test_no_changes() -> None:
    assert diff(GOOD, GOOD.model_copy(deep=True)) == []


def test_only_an_added_project_shows() -> None:
    data = GOOD.model_dump()
    data["projects"].append(
        {"name": "Invoice Bot", "tech": ["Python"], "bullets": ["Automated invoice checks."]}
    )
    new = ResumeContent.model_validate(data)
    assert diff(GOOD, new) == [
        {
            "section": "projects",
            "kind": "added",
            "label": "Invoice Bot",
            "before": None,
            "after": "Automated invoice checks.",
        }
    ]


def test_bullet_edits_removals_and_lists() -> None:
    new = GOOD.model_copy(deep=True)
    exp = new.experience[0]
    exp.bullets[0] = "Built a SQL dashboard that cut analysis time by 40%."
    exp.bullets.pop()
    exp.end = "Dec 2026"
    new.skills = [*new.skills[1:], "Jira"]
    new.education = []
    changes = diff(GOOD, new)
    kinds = [(c["section"], c["kind"], c["label"]) for c in changes]
    assert ("experience", "changed", "Product Analyst · Northwind Retail: end") in kinds
    assert ("experience", "changed", "Product Analyst · Northwind Retail: bullet") in kinds
    assert ("experience", "removed", "Product Analyst · Northwind Retail: bullet") in kinds
    assert ("skills", "added", "Jira") in kinds
    assert ("skills", "removed", "SQL") in kinds
    assert ("education", "removed", "B.Tech · Example Institute") in kinds
