"""T2.5, T2.6: exports are ATS-safe and read back the same."""

from app.resume.parser import parse_resume
from app.studio.export import filename, to_docx, to_pdf
from app.studio.schema import ResumeContent
from tests.test_ats import GOOD


def _bullets(content: ResumeContent) -> list[str]:
    return [b for x in content.experience for b in x.bullets]


def test_docx_reads_back_with_the_same_sections_and_bullets() -> None:
    parsed = parse_resume(to_docx(GOOD))
    assert {"summary", "experience", "projects", "education", "skills"} <= set(parsed.sections)
    assert parsed.bullets("experience") == _bullets(GOOD)
    assert parsed.bullets("projects") == GOOD.projects[0].bullets
    assert parsed.layout == {
        "pages": None,
        "two_column": False,
        "tables": 0,
        "images": 0,
        "links": [],
    }


def test_pdf_is_single_column_selectable_and_one_page() -> None:
    data = to_pdf(GOOD)
    parsed = parse_resume(data)
    assert parsed.layout == {
        "pages": 1,
        "two_column": False,
        "tables": 0,
        "images": 0,
        "links": ["linkedin.com/in/asha-rao-example"],
    }
    assert parsed.bullets("experience") == _bullets(GOOD)
    assert GOOD.contact.email in parsed.raw_text


def test_pdf_shrinks_to_fit_one_page_when_close() -> None:
    longer = GOOD.model_copy(deep=True)
    longer.experience = longer.experience * 4
    assert parse_resume(to_pdf(longer)).layout["pages"] == 1


def test_special_characters_are_kept() -> None:
    odd = GOOD.model_copy(deep=True)
    odd.experience[0].bullets = ["Grew R&D throughput <2x> for “Search” & Ads, 30% faster."]
    assert "R&D throughput <2x>" in parse_resume(to_pdf(odd)).raw_text


def test_filename() -> None:
    assert filename(GOOD, "AI PM / Razorpay", "pdf") == "Asha Rao - AI PM  Razorpay.pdf"
    assert filename(ResumeContent(), "", "docx") == "Resume.docx"
