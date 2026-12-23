"""T2.1 (file part): the uploaded file's layout is detected for ATS checks."""

from app.resume.parser import parse_resume
from tests.fixtures import sample_resume as s


def test_plain_pdf_is_single_column_one_page() -> None:
    layout = parse_resume(s.as_pdf()).layout
    assert layout == {"pages": 1, "two_column": False, "tables": 0, "images": 0, "links": []}


def test_right_aligned_dates_are_not_two_columns() -> None:
    assert parse_resume(s.as_pdf_right_dates()).layout["two_column"] is False


def test_two_column_pdf_is_detected() -> None:
    assert parse_resume(s.as_two_column_pdf()).layout["two_column"] is True


def test_table_in_pdf_is_detected() -> None:
    assert parse_resume(s.as_pdf_with_table()).layout["tables"] == 1


def test_page_count() -> None:
    assert parse_resume(s.as_two_page_pdf()).layout["pages"] == 2


def test_docx_layout() -> None:
    assert parse_resume(s.as_docx()).layout == {
        "pages": None,
        "two_column": False,
        "tables": 0,
        "images": 0,
        "links": [],
    }
    layout = parse_resume(s.as_docx_with_table_and_columns()).layout
    assert layout["two_column"] is True
    assert layout["tables"] == 1
