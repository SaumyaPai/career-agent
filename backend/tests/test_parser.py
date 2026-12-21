"""T1.1-T1.3: resume parsing from PDF and DOCX, and clear errors for bad files."""

import pytest

from app.resume.parser import MAX_UPLOAD_BYTES, ResumeError, parse_resume, split_sections
from tests.fixtures import sample_resume as sample

EXPECTED = {"header", "education", "experience", "projects", "skills", "certifications"}


@pytest.fixture(scope="module", params=["pdf", "docx"])
def parsed(request):
    data = sample.as_pdf() if request.param == "pdf" else sample.as_docx()
    return parse_resume(data)


def test_t1_1_t1_2_sections_found(parsed) -> None:
    assert EXPECTED <= set(parsed.sections)


def test_bullets_kept_whole(parsed) -> None:
    bullets = parsed.bullets("experience")
    assert len(bullets) == 4
    assert bullets[0] == (
        "Built a SQL dashboard tracking checkout funnel drop-off, cutting analysis time by 40%."
    )


def test_header_holds_name_and_contacts(parsed) -> None:
    header = " ".join(parsed.sections["header"])
    assert sample.NAME in header and sample.EMAIL in header


def test_pdf_and_docx_give_same_sections() -> None:
    pdf, docx = parse_resume(sample.as_pdf()), parse_resume(sample.as_docx())
    for section in EXPECTED - {"header"}:
        assert pdf.sections[section] == docx.sections[section], section


def test_source_type_detected() -> None:
    assert parse_resume(sample.as_pdf()).source_type == "pdf"
    assert parse_resume(sample.as_docx()).source_type == "docx"


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "empty"),
        (b"%PDF" + b"0" * (MAX_UPLOAD_BYTES + 1), "larger than 5 MB"),
        (sample.as_png(), "PDF or a Word"),
        (b"just some text", "PDF or a Word"),
        (b"PK\x03\x04not really a zip", "PDF or a Word"),
        (b"%PDF-1.4 broken", "could not be read"),
    ],
)
def test_t1_3_bad_files_rejected_with_clear_message(data: bytes, message: str) -> None:
    with pytest.raises(ResumeError, match=message):
        parse_resume(data)


def test_t1_3_scanned_pdf_rejected() -> None:
    with pytest.raises(ResumeError, match="scanned image"):
        parse_resume(sample.as_scanned_pdf())


def test_heading_variants_recognised() -> None:
    text = (
        "Name\nWork Experience\nRole\nCoursework & Certifications\nSQL\n"
        "Positions of Responsibility\nLead"
    )
    sections = split_sections(text)
    assert sections["experience"] == ["Role"]
    assert sections["skills"] == ["SQL"]
    assert sections["leadership"] == ["Lead"]


def test_wrapped_bullet_lines_are_joined() -> None:
    sections = split_sections("Projects\n- Built a tool that\nreads labels\n- Second")
    assert sections["projects"] == ["- Built a tool that reads labels", "- Second"]


def test_pdf_symbol_codes_become_bullets() -> None:
    from app.resume.parser import normalise

    assert normalise("(cid:127) Built a tool\n(cid:8226)Second") == "- Built a tool\n- Second"
