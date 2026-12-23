"""ATS score: fixed rules, so the same resume and job always get the same score.

Each check says what it found and how to fix it. Categories and their share of the score:
keywords 40, bullet quality 30, sections and contact 15, format and length 15. With no
keywords to compare against, the other three share the score.
"""

import re
from dataclasses import asdict, dataclass, field

from app.profile.anonymise import EMAIL_RE
from app.studio.keywords import coverage
from app.studio.schema import ResumeContent

CATEGORIES = {
    "keywords": ("Keywords", 40),
    "content": ("Bullet quality", 30),
    "sections": ("Sections and contact", 15),
    "format": ("Format and length", 15),
}

ACTION_VERBS = set(
    """achieved accelerated analysed analyzed architected automated boosted built championed
    collaborated conceived conducted coordinated created cut decreased defined delivered designed
    developed devised directed drove eliminated enabled engineered established evaluated executed
    expanded facilitated formulated founded generated grew guided identified implemented improved
    increased initiated innovated integrated interviewed introduced launched led managed mapped
    measured mentored migrated modelled modeled negotiated optimised optimized orchestrated
    organised organized owned partnered pioneered planned presented prioritised prioritized
    produced prototyped published ran reduced redesigned refactored researched resolved revamped
    saved scaled shipped simplified spearheaded standardised standardized streamlined structured
    synthesised synthesized tested trained transformed tripled doubled unified validated wrote
    authored benchmarked curated deployed drafted forecasted hired onboarded piloted
    quantified segmented surveyed tracked translated triaged""".split()
)
WEAK_PHRASES = [
    "responsible for", "worked on", "helped", "assisted", "various", "duties included",
    "tasked with", "involved in", "participated in",
]  # fmt: skip
PRONOUN_RE = re.compile(r"\b(i|me|my|we|our)\b", re.I)
NUMBER_RE = re.compile(r"\d")
PLACEHOLDER_RE = re.compile(r"\[[^\]]{1,30}\]")
LINKEDIN_RE = re.compile(r"linkedin\.com/", re.I)


@dataclass
class Check:
    id: str
    category: str
    status: str  # pass | warn | fail
    title: str
    detail: str = ""
    fix: str = ""
    items: list[str] = field(default_factory=list)
    weight: float = 1.0

    @property
    def value(self) -> float:
        return {"pass": 1.0, "warn": 0.5, "fail": 0.0}[self.status]


def _ratio_status(ratio: float, good: float, ok: float) -> str:
    return "pass" if ratio >= good else "warn" if ratio >= ok else "fail"


def _short(text: str, n: int = 70) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def content_checks(c: ResumeContent) -> list[Check]:
    bullets = c.all_bullets()
    if not bullets:
        return [
            Check(
                "bullets",
                "content",
                "fail",
                "No bullet points yet",
                fix="Add 2 to 5 bullets under each role and project: what you did and the result.",
                weight=4,
            )
        ]
    checks: list[Check] = []

    first = [re.sub(r"[^a-z]", "", b.split()[0].lower()) if b.split() else "" for b in bullets]
    weak_start = [b for b, w in zip(bullets, first, strict=True) if w not in ACTION_VERBS]
    ratio = 1 - len(weak_start) / len(bullets)
    checks.append(
        Check(
            "action_verbs",
            "content",
            _ratio_status(ratio, 0.8, 0.5),
            "Bullets start with an action verb",
            f"{len(bullets) - len(weak_start)} of {len(bullets)} do.",
            "Start each bullet with a strong past-tense verb: Built, Led, Launched, Reduced.",
            [_short(b) for b in weak_start[:5]],
            weight=1.5,
        )
    )

    unquantified = [b for b in bullets if not NUMBER_RE.search(PLACEHOLDER_RE.sub("", b))]
    ratio = 1 - len(unquantified) / len(bullets)
    checks.append(
        Check(
            "numbers",
            "content",
            _ratio_status(ratio, 0.5, 0.3),
            "Bullets show results with numbers",
            f"{len(bullets) - len(unquantified)} of {len(bullets)} have a number.",
            "Add a number to show impact: %, time saved, users, revenue, count.",
            [_short(b) for b in unquantified[:5]],
            weight=2,
        )
    )

    placeholders = [b for b in bullets if PLACEHOLDER_RE.search(b)]
    if placeholders:
        checks.append(
            Check(
                "placeholders",
                "content",
                "fail",
                "Fill in the [placeholders]",
                f"{len(placeholders)} bullet(s) still have a [placeholder].",
                "Replace each [placeholder] with your real number, or remove it.",
                [_short(b) for b in placeholders[:5]],
            )
        )

    bad_length = [b for b in bullets if not 8 <= len(b.split()) <= 32]
    ratio = 1 - len(bad_length) / len(bullets)
    checks.append(
        Check(
            "bullet_length",
            "content",
            _ratio_status(ratio, 0.8, 0.5),
            "Bullets are 1 to 2 lines long",
            f"{len(bullets) - len(bad_length)} of {len(bullets)} are 8 to 32 words.",
            "Keep bullets to 8 to 32 words: one achievement each.",
            [_short(b) for b in bad_length[:5]],
        )
    )

    weak = [b for b in bullets if any(p in b.lower() for p in WEAK_PHRASES)]
    checks.append(
        Check(
            "weak_phrases",
            "content",
            "pass" if not weak else "warn",
            "No weak phrases",
            "None found." if not weak else f"{len(weak)} bullet(s) use weak phrases.",
            "Replace 'responsible for', 'worked on', 'helped' with what you actually did.",
            [_short(b) for b in weak[:5]],
        )
    )

    pronouns = [b for b in bullets if PRONOUN_RE.search(b)]
    checks.append(
        Check(
            "pronouns",
            "content",
            "pass" if not pronouns else "warn",
            "No 'I', 'my' or 'we'",
            "None found." if not pronouns else f"{len(pronouns)} bullet(s) use them.",
            "Drop personal pronouns: resumes are written without them.",
            [_short(b) for b in pronouns[:5]],
            weight=0.5,
        )
    )

    uneven = [f"{x.title} · {x.company}" for x in c.experience if not 1 <= len(x.bullets) <= 6]
    checks.append(
        Check(
            "bullets_per_role",
            "content",
            "pass" if not uneven else "warn",
            "Each role has 1 to 6 bullets",
            "All good." if not uneven else f"{len(uneven)} role(s) need attention.",
            "Give each role 2 to 5 bullets; most recent roles get the most.",
            uneven[:5],
        )
    )
    return checks


def section_checks(c: ResumeContent) -> list[Check]:
    ct = c.contact
    checks = [
        Check(
            "name",
            "sections",
            "pass" if ct.full_name else "fail",
            "Name at the top",
            fix="Add your full name in Contact.",
        ),
        Check(
            "email",
            "sections",
            "pass" if ct.email and EMAIL_RE.fullmatch(ct.email.strip()) else "fail",
            "Email address",
            fix="Add a professional email address in Contact.",
            weight=1.5,
        ),
        Check(
            "phone",
            "sections",
            "pass" if ct.phone and len(re.sub(r"\D", "", ct.phone)) >= 8 else "fail",
            "Phone number",
            fix="Add a phone number with country code, e.g. +91.",
        ),
        Check(
            "linkedin",
            "sections",
            "pass" if any(LINKEDIN_RE.search(link) for link in ct.links) else "warn",
            "LinkedIn link",
            fix="Add your LinkedIn profile link in Contact.",
            weight=0.5,
        ),
        Check(
            "experience",
            "sections",
            "pass" if c.experience or c.projects else "fail",
            "Experience or projects",
            fix="Add work experience, internships or projects.",
            weight=2,
        ),
        Check(
            "education",
            "sections",
            "pass" if c.education else "warn",
            "Education",
            fix="Add your degree, college and year.",
        ),
        Check(
            "skills",
            "sections",
            "pass" if len(c.skills) >= 5 else "warn",
            "Skills section",
            f"{len(c.skills)} skills listed.",
            "List at least 5 skills and tools that match the roles you want.",
        ),
    ]
    return checks


def format_checks(c: ResumeContent) -> list[Check]:
    ct = c.contact
    contact_text = " ".join(
        filter(None, [ct.full_name, ct.email, ct.phone, ct.location, *ct.links])
    )
    words = len(c.plain_text().split()) + len(contact_text.split())
    length = "pass" if words <= 600 else "warn" if words <= 750 else "fail"
    no_dates = [f"{x.title} · {x.company}" for x in c.experience if not (x.start or x.end)]
    checks = [
        Check(
            "length",
            "format",
            length,
            "Fits on one page",
            f"About {words} words.",
            "Aim for one page (about 600 words) with up to 3 years of experience: cut older or "
            "weaker bullets.",
            weight=2,
        ),
        Check(
            "dates",
            "format",
            "pass" if not no_dates else "warn",
            "Dates on every role",
            fix="Add start and end dates (e.g. Jul 2024 – Present) to each role.",
            items=no_dates[:5],
        ),
    ]
    if c.summary:
        n = len(c.summary.split())
        checks.append(
            Check(
                "summary",
                "format",
                "pass" if n <= 60 else "warn",
                "Summary is short",
                f"{n} words.",
                "Keep the summary to 2 to 3 lines (under 60 words).",
                weight=0.5,
            )
        )
    return checks


def file_checks(layout: dict | None) -> list[dict]:
    """Checks on the uploaded file itself. Exports from the studio always pass these."""
    if not layout:
        return []
    out: list[Check] = [
        Check(
            "two_column",
            "file",
            "fail" if layout.get("two_column") else "pass",
            "Single column",
            fix="Many ATS read two-column layouts out of order. Export from the studio for a "
            "single-column file.",
        ),
        Check(
            "tables",
            "file",
            "warn" if layout.get("tables") else "pass",
            "No tables",
            fix="Text inside tables is often skipped by ATS. Use plain lines instead.",
        ),
        Check(
            "images",
            "file",
            "warn" if layout.get("images") else "pass",
            "No images or icons",
            fix="ATS can't read images: remove photos and icons, write the text instead.",
        ),
    ]
    pages = layout.get("pages")
    if pages:
        out.append(
            Check(
                "pages",
                "file",
                "pass" if pages == 1 else "warn" if pages == 2 else "fail",
                "One page",
                f"{pages} page(s).",
                "Keep it to one page with up to 3 years of experience.",
            )
        )
    return [_public(ch) for ch in out]


def _public(ch: Check) -> dict:
    d = asdict(ch)
    d.pop("weight")
    return d


def score(
    content: ResumeContent,
    keywords: list[str],
    keyword_source: str,
    layout: dict | None = None,
) -> dict:
    found, missing = coverage(keywords, content.plain_text()) if keywords else ([], [])
    checks = content_checks(content) + section_checks(content) + format_checks(content)
    categories = []
    total = weights = 0.0
    for cid, (label, share) in CATEGORIES.items():
        if cid == "keywords":
            if not keywords:
                continue
            value = len(found) / len(keywords)
        else:
            own = [ch for ch in checks if ch.category == cid]
            value = sum(ch.value * ch.weight for ch in own) / sum(ch.weight for ch in own)
        categories.append({"id": cid, "label": label, "score": round(value * 100)})
        total += value * share
        weights += share
    return {
        "score": round(total / weights * 100),
        "categories": categories,
        "checks": [_public(ch) for ch in checks],
        "keywords": {"source": keyword_source, "found": found, "missing": missing},
        "file_checks": file_checks(layout),
    }
