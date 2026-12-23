"""Turn an uploaded resume (PDF or DOCX) into plain text and named sections."""

import io
import re
import zipfile
from dataclasses import dataclass, field

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
# A real text PDF resume has far more than this; less means it is a scan or an image.
MIN_TEXT_CHARS = 200


class ResumeError(ValueError):
    """A problem with the uploaded file that the user can fix. The message is shown to them."""


@dataclass
class ParsedResume:
    source_type: str  # "pdf" or "docx"
    raw_text: str
    # Canonical section name -> lines in that section. "header" holds lines before any heading.
    sections: dict[str, list[str]] = field(default_factory=dict)
    # How the original file is laid out (ATS checks): pages, two_column, tables, images.
    layout: dict = field(default_factory=dict)

    def bullets(self, section: str) -> list[str]:
        return [ln[2:] for ln in self.sections.get(section, []) if ln.startswith("- ")]


# Heading text (lowercase, letters and spaces only) -> canonical section name.
SECTION_ALIASES: dict[str, str] = {
    "summary": "summary",
    "profile": "summary",
    "professional summary": "summary",
    "objective": "summary",
    "about me": "summary",
    "education": "education",
    "academic background": "education",
    "academics": "education",
    "academic qualifications": "education",
    "educational qualifications": "education",
    "educational qualification": "education",
    "educational background": "education",
    "education details": "education",
    "qualifications": "education",
    "education and certifications": "education",
    "education and training": "education",
    "education and credentials": "education",
    "experience": "experience",
    "professional experience": "experience",
    "work experience": "experience",
    "employment": "experience",
    "employment history": "experience",
    "internships": "experience",
    "work history": "experience",
    "projects": "projects",
    "project experience": "projects",
    "side projects": "projects",
    "personal projects": "projects",
    "academic projects": "projects",
    "key projects": "projects",
    "skills": "skills",
    "technical skills": "skills",
    "key skills": "skills",
    "core skills": "skills",
    "skills and tools": "skills",
    "coursework and certifications": "skills",
    "certifications": "certifications",
    "certificates": "certifications",
    "licenses and certifications": "certifications",
    "coursework": "coursework",
    "relevant coursework": "coursework",
    "achievements": "achievements",
    "awards": "achievements",
    "honors and awards": "achievements",
    "position of responsibility": "leadership",
    "positions of responsibility": "leadership",
    "leadership": "leadership",
    "extra curricular activities": "extracurricular",
    "extracurricular activities": "extracurricular",
    "extracurriculars": "extracurricular",
    "volunteering": "extracurricular",
    "publications": "publications",
    "languages": "languages",
    "interests": "interests",
}

# Bullet glyphs, plus "(cid:NNN)", which pdfminer prints for symbols a PDF font does not map.
BULLET_RE = re.compile(r"^\s*(?:[•●▪◦‣∙·\-–—*]|\(cid:\d+\))\s*(?=\S)")


def detect_type(data: bytes) -> str:
    if data.startswith(b"%PDF"):
        return "pdf"
    if data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            pass
    raise ResumeError("Please upload your resume as a PDF or a Word (.docx) file.")


def _column_starts(words: list[dict], width: float) -> tuple[int, int]:
    """(lines with text starting mid-page, all lines). Mid-page starts mean a second column;
    right-aligned dates start further right and are not counted."""
    lines: dict[int, list[dict]] = {}
    for w in words:
        lines.setdefault(round(w["top"] / 3), []).append(w)
    mid = total = 0
    for line in lines.values():
        line.sort(key=lambda w: w["x0"])
        total += 1
        gap = 0.04 * width
        starts = [line[0]["x0"]] + [
            b["x0"] for a, b in zip(line, line[1:], strict=False) if b["x0"] - a["x1"] > gap
        ]
        if any(0.33 * width <= x <= 0.62 * width for x in starts):
            mid += 1
    return mid, total


def clean_links(uris: list[str]) -> list[str]:
    """Web links behind clickable text (e.g. "LinkedIn"), without repeats or email links."""
    out: list[str] = []
    for uri in uris:
        uri = (uri or "").strip()
        if not re.match(r"https?://", uri, re.I):
            continue
        short = re.sub(r"^https?://(www\.)?", "", uri, flags=re.I).rstrip("/")
        if short and short.lower() not in {o.lower() for o in out}:
            out.append(short[:200])
    return out[:10]


def _pdf_read(data: bytes) -> tuple[str, dict]:
    import pdfplumber

    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            texts, mid, total, tables, images = [], 0, 0, 0, 0
            uris: list[str] = []
            for page in pdf.pages:
                uris += [h.get("uri") or "" for h in page.hyperlinks]
                texts.append(page.extract_text(x_tolerance=1.5) or "")
                m, t = _column_starts(page.extract_words(x_tolerance=1.5), float(page.width))
                mid, total = mid + m, total + t
                tables += sum(
                    1
                    for tb in page.find_tables()
                    if len(tb.rows) >= 2 and len(tb.rows[0].cells) >= 2
                )
                images += len(page.images)
            layout = {
                "pages": len(pdf.pages),
                "two_column": total >= 8 and mid / total >= 0.25,
                "tables": tables,
                "images": images,
                "links": clean_links(uris),
            }
    except Exception as exc:  # pdfminer raises many types for broken files
        raise ResumeError("This PDF could not be read. Try exporting it again.") from exc
    return "\n".join(texts), layout


def _docx_read(data: bytes) -> tuple[str, dict]:
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise ResumeError("This Word file could not be read. Try saving it again.") from exc
    lines: list[str] = []
    for para in document.paragraphs:
        text = para.text
        style = (para.style.name or "").lower() if para.style is not None else ""
        if text.strip() and "list" in style and not BULLET_RE.match(text):
            text = "- " + text
        lines.append(text)
    for table in document.tables:
        for row in table.rows:
            lines.append("  ".join(cell.text for cell in row.cells))
    xml = document.element.xml
    columns = [int(n) for n in re.findall(r'<w:cols [^>]*w:num="(\d+)"', xml)]
    layout = {
        "pages": None,  # Word decides page breaks when it opens the file
        "two_column": any(n > 1 for n in columns),
        "tables": sum(1 for t in document.tables if len(t.rows) >= 2 and len(t.columns) >= 2),
        "images": xml.count("<pic:pic"),
        "links": clean_links(
            [r.target_ref for r in document.part.rels.values() if r.reltype.endswith("/hyperlink")]
        ),
    }
    return "\n".join(lines), layout


def normalise(text: str) -> str:
    out: list[str] = []
    for line in text.replace("\r", "\n").split("\n"):
        line = line.replace("\u00a0", " ").replace("\t", " ")
        line = re.sub(r" {2,}", " ", line).strip()
        if not line:
            continue
        line = BULLET_RE.sub("- ", line)
        out.append(line)
    return "\n".join(out)


def _heading_key(line: str) -> str | None:
    if line.startswith("- ") or len(line) > 45:
        return None
    key = line.lower().replace("&", " and ")
    key = re.sub(r"[^a-z ]", " ", key)
    key = re.sub(r" +", " ", key).strip()
    return SECTION_ALIASES.get(key)


def split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.split("\n"):
        key = _heading_key(line)
        if key:
            current = key
            sections.setdefault(current, [])
            continue
        # Join a wrapped line onto the bullet above it (PDFs break long bullets).
        body = sections[current]
        if body and body[-1].startswith("- ") and not line.startswith("- ") and line[:1].islower():
            body[-1] = f"{body[-1]} {line}"
        else:
            body.append(line)
    return {k: v for k, v in sections.items() if v or k != "header"}


def parse_resume(data: bytes) -> ParsedResume:
    if not data:
        raise ResumeError("The file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ResumeError("The file is larger than 5 MB. Please upload a smaller file.")
    source_type = detect_type(data)
    raw, layout = _pdf_read(data) if source_type == "pdf" else _docx_read(data)
    text = normalise(raw)
    if len(re.sub(r"\s", "", text)) < MIN_TEXT_CHARS:
        if source_type == "pdf":
            raise ResumeError(
                "This PDF looks like a scanned image, so its text can't be read. "
                "Please upload a PDF exported from Word or Google Docs."
            )
        raise ResumeError("This file has too little text to be a resume.")
    return ParsedResume(
        source_type=source_type, raw_text=text, sections=split_sections(text), layout=layout
    )
