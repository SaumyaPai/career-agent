"""ATS-safe exports (tests T2.5, T2.6): one column, standard headings, real text, no tables,
no images. The PDF shrinks its font slightly to fit one page when it can."""

import io
import re
from xml.sax.saxutils import escape

from app.studio.schema import ResumeContent

HEADINGS = [
    ("summary", "Summary"),
    ("experience", "Experience"),
    ("projects", "Projects"),
    ("education", "Education"),
    ("skills", "Skills"),
    ("certifications", "Certifications"),
]


def _dates(start: str | None, end: str | None) -> str:
    return " – ".join(p for p in (start, end) if p)


def _lines(c: ResumeContent) -> list[tuple[str, str]]:
    """The resume as (kind, text) lines: name, contact, heading, item, bullet, text."""
    ct = c.contact
    out: list[tuple[str, str]] = []
    if ct.full_name:
        out.append(("name", ct.full_name))
    contact = " | ".join(p for p in (ct.email, ct.phone, ct.location, *ct.links) if p)
    if contact:
        out.append(("contact", contact))
    for key, title in HEADINGS:
        body: list[tuple[str, str]] = []
        if key == "summary" and c.summary:
            body.append(("text", c.summary))
        elif key == "experience":
            for x in c.experience:
                head = ", ".join(p for p in (x.title, x.company, x.location) if p)
                when = _dates(x.start, x.end)
                body.append(("item", f"{head}  {when}".strip()))
                body += [("bullet", b) for b in x.bullets]
        elif key == "projects":
            for p in c.projects:
                head = p.name + (f" | {', '.join(p.tech)}" if p.tech else "")
                body.append(("item", f"{head}  {p.date or ''}".strip()))
                body += [("bullet", b) for b in p.bullets]
        elif key == "education":
            for e in c.education:
                head = ", ".join(x for x in (e.degree, e.field, e.institution) if x)
                extra = " · ".join(x for x in (_dates(e.start, e.end), e.score) if x)
                body.append(("item", f"{head}  {extra}".strip()))
        elif key == "skills" and c.skills:
            body.append(("text", ", ".join(c.skills)))
        elif key == "certifications":
            body += [("bullet", cert) for cert in c.certifications]
        if body:
            out.append(("heading", title))
            out += body
    return out


def filename(content: ResumeContent, version_name: str, ext: str) -> str:
    base = " - ".join(p for p in (content.contact.full_name, version_name) if p) or "Resume"
    base = re.sub(r"[^\w .-]", "", base).strip() or "Resume"
    return f"{base[:80]}.{ext}"


def to_docx(content: ResumeContent) -> bytes:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt

    document = docx.Document()
    for section in document.sections:
        section.left_margin = section.right_margin = Inches(0.6)
        section.top_margin = section.bottom_margin = Inches(0.5)
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(2)

    for kind, text in _lines(content):
        if kind == "name":
            p = document.add_paragraph()
            run = p.add_run(text)
            run.bold = True
            run.font.size = Pt(16)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif kind == "contact":
            p = document.add_paragraph(text)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif kind == "heading":
            h = document.add_heading(text, level=2)
            h.paragraph_format.space_before = Pt(8)
        elif kind == "item":
            document.add_paragraph().add_run(text).bold = True
        elif kind == "bullet":
            document.add_paragraph(text, style="List Bullet")
        else:
            document.add_paragraph(text)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _linked(contact_line: str) -> str:
    """The contact line with web links clickable (the address stays visible for ATS)."""
    parts = []
    for part in contact_line.split(" | "):
        if re.match(r"^(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?$", part) and "@" not in part:
            href = part if part.startswith("http") else f"https://{part}"
            parts.append(f'<a href="{escape(href, {chr(34): "&quot;"})}">{escape(part)}</a>')
        else:
            parts.append(escape(part))
    return " | ".join(parts)


def _pdf(content: ResumeContent, size: float) -> tuple[bytes, int]:
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    base = ParagraphStyle("base", fontName="Helvetica", fontSize=size, leading=size * 1.3)
    styles = {
        "name": ParagraphStyle(
            "name", parent=base, fontName="Helvetica-Bold", fontSize=size + 6,
            leading=(size + 6) * 1.2, alignment=TA_CENTER,
        ),
        "contact": ParagraphStyle("contact", parent=base, alignment=TA_CENTER, spaceAfter=4),
        "heading": ParagraphStyle(
            "heading", parent=base, fontName="Helvetica-Bold", fontSize=size + 1.5,
            spaceBefore=6, spaceAfter=2,
        ),
        "item": ParagraphStyle("item", parent=base, fontName="Helvetica-Bold", spaceBefore=3),
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=10, bulletIndent=2),
        "text": base,
    }  # fmt: skip
    story = []
    for kind, text in _lines(content):
        if kind == "bullet":
            story.append(Paragraph(escape(text), styles["bullet"], bulletText="•"))
        elif kind == "contact":
            story.append(Paragraph(_linked(text), styles[kind]))
        else:
            story.append(Paragraph(escape(text), styles[kind]))
        if kind == "contact":
            story.append(Spacer(1, 2))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm, title="Resume",
    )  # fmt: skip
    doc.build(story)
    return buf.getvalue(), doc.page


def to_pdf(content: ResumeContent) -> bytes:
    data = b""
    for size in (10.5, 10, 9.5, 9):
        data, pages = _pdf(content, size)
        if pages == 1:
            break
    return data
