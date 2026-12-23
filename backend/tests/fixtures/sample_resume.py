"""A made-up resume used in tests, rendered as PDF, DOCX and a scanned image on demand.

Nobody real: the name, contacts and employers are invented.
"""

import io

NAME = "Asha Rao"
EMAIL = "asha.rao@example.com"
PHONE = "+91 90000 12345"
EMPLOYERS = ["Northwind Retail", "Contoso Health"]

SECTIONS: list[tuple[str, list[str]]] = [
    (
        "EDUCATION",
        [
            "B.Tech, Computer Science, Example Institute of Technology 2021 - 2025",
        ],
    ),
    (
        "PROFESSIONAL EXPERIENCE",
        [
            "Product Analyst, Northwind Retail, Bengaluru Jul 2025 - Present",
            "- Built a SQL dashboard tracking checkout funnel drop-off, cutting analysis time by 40%.",
            "- Ran 6 A/B tests on the cart page with design and engineering, lifting conversion 3%.",
            "- Wrote PRDs for a returns automation tool used by 200 support agents.",
            "Business Analyst Intern, Contoso Health, Mumbai Jan 2025 - Jun 2025",
            "- Analysed cohort retention in Python and Excel for a telehealth app.",
        ],
    ),
    (
        "PROJECTS",
        [
            "Resume Helper | Python, FastAPI, LLM APIs Nov 2025",
            "- Built an LLM tool that rewrites resume bullets, evaluated on 50 samples.",
        ],
    ),
    (
        "SKILLS",
        [
            "Product: PRDs, Roadmapping, User Research, A/B Testing, Wireframes",
            "Technical: Python, SQL, FastAPI, LLM APIs, Figma, Excel",
        ],
    ),
    (
        "CERTIFICATIONS",
        [
            "Product Management Certificate, Example Academy",
        ],
    ),
]


def as_text() -> str:
    lines = [NAME, f"{EMAIL} | {PHONE} | linkedin.com/in/asha-rao-example"]
    for heading, body in SECTIONS:
        lines.append(heading)
        lines.extend(body)
    return "\n".join(lines)


def as_pdf() -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = A4[1] - 50
    for line in as_text().split("\n"):
        text = line.replace("- ", "• ", 1) if line.startswith("- ") else line
        c.setFont("Helvetica-Bold" if line.isupper() else "Helvetica", 9.5)
        c.drawString(40, y, text)
        y -= 15
    c.save()
    return buf.getvalue()


def as_docx() -> bytes:
    import docx

    document = docx.Document()
    document.add_paragraph(NAME)
    document.add_paragraph(f"{EMAIL} | {PHONE} | linkedin.com/in/asha-rao-example")
    for heading, body in SECTIONS:
        document.add_heading(heading.title(), level=2)
        for line in body:
            if line.startswith("- "):
                document.add_paragraph(line[2:], style="List Bullet")
            else:
                document.add_paragraph(line)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def as_scanned_pdf() -> bytes:
    """An image-only PDF, like a phone scan: no extractable text."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (1240, 1754), "white")
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(as_text().split("\n")):
        draw.text((60, 60 + i * 28), line, fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PDF")
    return buf.getvalue()


def as_png() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "white").save(buf, format="PNG")
    return buf.getvalue()


def _lines() -> list[str]:
    return [
        ln.replace("- ", "• ", 1) if ln.startswith("- ") else ln for ln in as_text().split("\n")
    ]


def as_pdf_right_dates() -> bytes:
    """Single column with dates pushed to the right edge, as many templates do."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = A4[1] - 50
    for line in _lines():
        c.setFont("Helvetica", 9.5)
        for date in ("Jul 2025 - Present", "Jan 2025 - Jun 2025", "2021 - 2025", "Nov 2025"):
            if line.endswith(date):
                c.drawString(40, y, line[: -len(date)].strip())
                c.drawRightString(A4[0] - 40, y, date)
                break
        else:
            c.drawString(40, y, line)
        y -= 15
    c.save()
    return buf.getvalue()


def as_two_column_pdf() -> bytes:
    """Skills and education in a left column, experience in a right column."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    lines = _lines()
    split = lines.index("PROFESSIONAL EXPERIENCE")
    left = lines[:split] + [ln for ln in lines if ln.startswith(("Product:", "Technical:"))]
    right = [ln for ln in lines[split:] if not ln.startswith(("Product:", "Technical:"))]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for x, col, start in ((40, left, 50), (A4[0] * 0.45, right, 57)):
        y = A4[1] - start
        for line in col:
            c.setFont("Helvetica", 8)
            c.drawString(x, y, line[:60])
            y -= 14
    c.save()
    return buf.getvalue()


def as_pdf_with_table() -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

    styles = getSampleStyleSheet()
    story = [Paragraph(ln, styles["Normal"]) for ln in _lines()]
    table = Table([["Skill", "Level"], ["SQL", "Advanced"], ["Python", "Intermediate"]])
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, "black")]))
    story.append(table)
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4).build(story)
    return buf.getvalue()


def as_two_page_pdf() -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for _page in range(2):
        y = A4[1] - 50
        for line in _lines():
            c.setFont("Helvetica", 9.5)
            c.drawString(40, y, line)
            y -= 15
        c.showPage()
    c.save()
    return buf.getvalue()


def as_docx_with_table_and_columns() -> bytes:
    import docx
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    document = docx.Document(io.BytesIO(as_docx()))
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Skill", "Level"
    table.cell(1, 0).text, table.cell(1, 1).text = "SQL", "Advanced"
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), "2")
    document.sections[0]._sectPr.append(cols)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def as_pdf_with_link_text() -> bytes:
    """Contact line shows only the words "LinkedIn" and "Portfolio"; the addresses are links."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = A4[1] - 50
    lines = as_text().split("\n")
    lines[1] = f"{EMAIL} | {PHONE} | LinkedIn | Portfolio"
    for i, line in enumerate(lines):
        c.setFont("Helvetica", 9.5)
        c.drawString(40, y, line.replace("- ", "• ", 1) if line.startswith("- ") else line)
        if i == 1:
            x = 40 + c.stringWidth(f"{EMAIL} | {PHONE} | ", "Helvetica", 9.5)
            c.linkURL("https://www.linkedin.com/in/asha-rao-example/", (x, y - 2, x + 40, y + 9))
            c.linkURL("mailto:" + EMAIL, (40, y - 2, 120, y + 9))
            c.linkURL("https://asha.example.com", (x + 50, y - 2, x + 95, y + 9))
        y -= 15
    c.save()
    return buf.getvalue()


def as_docx_with_link_text() -> bytes:
    import docx
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    document = docx.Document()
    document.add_paragraph(NAME)
    para = document.add_paragraph(f"{EMAIL} | {PHONE} | ")
    rid = document.part.relate_to(
        "https://www.linkedin.com/in/asha-rao-example", RT.HYPERLINK, is_external=True
    )
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "LinkedIn"
    run.append(text)
    link.append(run)
    para._p.append(link)
    for heading, body in SECTIONS:
        document.add_heading(heading.title(), level=2)
        for line in body:
            document.add_paragraph(line[2:] if line.startswith("- ") else line)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()
