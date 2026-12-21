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
