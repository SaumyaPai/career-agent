"""Build a Profile from a parsed resume: AI when configured, plain rules otherwise.

Everything the AI returns is checked against the resume text, so it can't add skills or
bullets that aren't there (test T1.4).
"""

import difflib
import json
import logging
import re

from pydantic import ValidationError

from app.ai.llm import LLMError, LLMRouter
from app.profile.schema import EducationItem, ExperienceItem, Profile, ProjectItem
from app.resume.parser import ParsedResume

log = logging.getLogger(__name__)

SYSTEM = """You extract structured data from resumes. Reply with one JSON object only.
Rules:
- Copy facts exactly as written. Never invent or reword anything.
- Bullets: copy each bullet's text verbatim, without the leading dash.
- skills: individual skills or tools named anywhere in the resume (not sentences).
- years_experience: total full-time work years (internships count as 0.5 x their duration),
  as a number; null if unclear.
- Use null for missing fields."""

SHAPE = {
    "full_name": "string or null",
    "headline": "short current role line or null",
    "years_experience": "number or null",
    "skills": ["string"],
    "experience": [
        {"title": "", "company": "", "location": None, "start": None, "end": None, "bullets": [""]}
    ],
    "projects": [{"name": "", "tech": [""], "date": None, "bullets": [""]}],
    "education": [
        {"degree": "", "institution": "", "field": None, "start": None, "end": None, "score": None}
    ],
    "certifications": ["string"],
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9+#]", "", s.lower())


def _in_text(term: str, text_norm: str) -> bool:
    t = _norm(term)
    return bool(t) and t in text_norm


def _mostly_in_text(term: str, text_norm: str) -> bool:
    """Most of the name's words appear (the AI may add a city or expand "&")."""
    words = [w for w in re.findall(r"[a-z0-9]+", term.lower()) if len(w) > 2]
    words = [w for w in words if w not in {"the", "and", "for"}]
    return bool(words) and sum(w in text_norm for w in words) / len(words) >= 0.6


def _edu_supported(e: EducationItem, text_norm: str) -> bool:
    return any(
        _in_text(x, text_norm) or _mostly_in_text(x, text_norm)
        for x in (e.institution, e.degree)
        if x
    )


def ground(profile: Profile, parsed: ParsedResume) -> Profile:
    """Drop anything the resume doesn't support; snap bullets to the resume's own wording."""
    text_norm = _norm(parsed.raw_text)
    source_bullets = [
        ln[2:] for lines in parsed.sections.values() for ln in lines if ln.startswith("- ")
    ]

    def snap(bullets: list[str]) -> list[str]:
        out = []
        for b in bullets:
            match = difflib.get_close_matches(b, source_bullets, n=1, cutoff=0.75)
            if match and match[0] not in out:
                out.append(match[0])
        return out

    profile.skills = [s for s in profile.skills if _in_text(s, text_norm)]
    profile.certifications = [c for c in profile.certifications if _in_text(c, text_norm)]
    for exp in profile.experience:
        exp.bullets = snap(exp.bullets)
    for proj in profile.projects:
        proj.bullets = snap(proj.bullets)
        proj.tech = [t for t in proj.tech if _in_text(t, text_norm)]
    profile.experience = [e for e in profile.experience if _in_text(e.company, text_norm)]
    profile.education = [e for e in profile.education if _edu_supported(e, text_norm)]
    if profile.full_name and not _in_text(profile.full_name, text_norm):
        profile.full_name = None
    return profile


DEGREE_RE = re.compile(
    r"\b(b\.?\s?tech|m\.?\s?tech|b\.?\s?e\b|m\.?\s?e\b|b\.?\s?sc|m\.?\s?sc|b\.?\s?com|"
    r"m\.?\s?com|b\.?\s?a\b|m\.?\s?a\b|bba|bca|mba|mca|pgdm|pgp|ph\.?\s?d|bachelor|master|"
    r"diploma|class\s+(?:x|xii|10|12)\b|1[02]th|hsc|ssc|cbse|icse|integrated)",
    re.I,
)
INSTITUTION_RE = re.compile(
    r"\b(university|institute|college|school|academy|vidyalaya|iit|iim|nit|iiit|bits|"
    r"nmims|xlri|isb|polytechnic)\b",
    re.I,
)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b|\bpresent\b", re.I)
SCORE_RE = re.compile(
    r"(?:c?gpa|cpi|percentage|score)\s*[:\-]?\s*\d+(?:\.\d+)?(?:\s*/\s*\d+)?|\d+(?:\.\d+)?\s*%"
    r"|\d+(?:\.\d+)?\s*(?:c?gpa|cpi)",
    re.I,
)
MONTH = r"(?:\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)"
DATE_RANGE_RE = re.compile(
    rf"({MONTH}?(?:19|20)\d{{2}})\s*(?:-|–|—|to)\s*({MONTH}?(?:19|20)\d{{2}}|present)", re.I
)
SPLIT_RE = re.compile(r"\s[|•·]\s|,\s|\s[–—-]\s|\s{2,}")


def _parts(line: str) -> list[str]:
    return [p.strip(" .") for p in SPLIT_RE.split(line) if p.strip(" .")]


def heuristic_education(lines: list[str]) -> list[EducationItem]:
    """Degree, college, years and grade from the Education section's lines."""
    items: list[dict] = []
    cur: dict = {}
    for raw in lines:
        line = raw[2:] if raw.startswith("- ") else raw
        has_degree = bool(DEGREE_RE.search(line))
        has_inst = bool(INSTITUTION_RE.search(line))
        if (has_degree and cur.get("degree")) or (has_inst and cur.get("institution")):
            items.append(cur)
            cur = {}
        rest = line
        if m := SCORE_RE.search(rest):
            cur.setdefault("score", m.group(0).strip())
            rest = rest.replace(m.group(0), " ")
        if m := DATE_RANGE_RE.search(rest):
            cur.setdefault("start", m.group(1).strip())
            cur.setdefault("end", m.group(2).strip())
            rest = rest.replace(m.group(0), " ")
        elif years := YEAR_RE.findall(rest):
            cur.setdefault("end", years[-1])
            for y in years:
                rest = rest.replace(y, " ")
        for part in _parts(rest):
            part = part.strip(" |:-–")
            if not part or len(part) > 120:
                continue
            if INSTITUTION_RE.search(part) and not cur.get("institution"):
                cur["institution"] = part
            elif DEGREE_RE.search(part) and not cur.get("degree"):
                if m := re.match(r"(.+?)\s*\((.+)\)\s*$", part):
                    cur["degree"], cur["field"] = m.group(1).strip(), m.group(2).strip()
                    continue
                degree, *field = re.split(r"\s+in\s+", part, maxsplit=1, flags=re.I)
                cur["degree"] = degree.strip()
                if field and field[0].strip():
                    cur["field"] = field[0].strip()
            elif cur.get("degree") and not cur.get("field") and not cur.get("institution"):
                cur["field"] = part
    if cur:
        items.append(cur)
    out = []
    for it in items:
        if it.get("degree") or it.get("institution"):
            out.append(EducationItem(**{"degree": "", "institution": "", **it}))
    return out[:6]


def heuristic_projects(lines: list[str]) -> list[ProjectItem]:
    projects: list[ProjectItem] = []
    for line in lines:
        if line.startswith("- "):
            if projects:
                projects[-1].bullets.append(line[2:])
            continue
        name, _, rest = line.partition("|")
        date = None
        if m := re.search(r"((?:[a-z]{3,9}\.?\s+)?(?:19|20)\d{2})\s*$", rest or name, re.I):
            date = m.group(1)
            if rest:
                rest = rest[: m.start()]
            else:
                name = name[: m.start()]
        tech = [t.strip() for t in rest.split(",") if t.strip()]
        projects.append(ProjectItem(name=name.strip(" -–"), tech=tech, date=date))
    return [p for p in projects if p.name][:10]


def heuristic_profile(parsed: ParsedResume) -> Profile:
    """A basic profile from section rules alone, used when no AI is available."""
    header = parsed.sections.get("header", [])
    name = header[0] if header and len(header[0].split()) <= 5 else None
    skills: list[str] = []
    for line in parsed.sections.get("skills", []):
        line = line.split(":", 1)[1] if ":" in line else line
        skills += [
            s.strip(" .") for s in re.split(r"[,|;]|\s/\s", line) if 0 < len(s.strip()) <= 40
        ]
    experience = []
    for line in parsed.sections.get("experience", []):
        if line.startswith("- "):
            if experience:
                experience[-1].bullets.append(line[2:])
        else:
            bits = [b.strip() for b in line.split(",")]
            title = bits[0]
            company = bits[1] if len(bits) > 1 else ""
            experience.append(ExperienceItem(title=title, company=company))
    return Profile(
        full_name=name,
        skills=skills,
        experience=experience,
        projects=heuristic_projects(parsed.sections.get("projects", [])),
        education=heuristic_education(parsed.sections.get("education", [])),
        certifications=list(parsed.sections.get("certifications", [])),
    )


def extract_profile(parsed: ParsedResume, llm: LLMRouter) -> tuple[Profile, str]:
    """Returns the profile and how it was made: "ai" or "rules"."""
    if llm.can_take_personal_data():
        user = (
            "Return JSON shaped like:\n"
            + json.dumps(SHAPE)
            + "\n\nResume:\n<<<\n"
            + parsed.raw_text[:20000]
            + "\n>>>"
        )
        try:
            data = llm.complete_json(SYSTEM, user, personal_data=True)
            profile = ground(Profile.model_validate(data), parsed)
            # Fill a section the AI missed from the plain rules.
            if not profile.education or not profile.projects:
                rules = ground(heuristic_profile(parsed), parsed)
                profile.education = profile.education or rules.education
                profile.projects = profile.projects or rules.projects
            return profile, "ai"
        except (LLMError, ValidationError) as exc:
            log.warning("AI profile extraction failed, using rules: %s", exc)
    return ground(heuristic_profile(parsed), parsed), "rules"
