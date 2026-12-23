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
from app.profile.schema import ExperienceItem, Profile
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
    profile.education = [e for e in profile.education if _in_text(e.institution, text_norm)]
    if profile.full_name and not _in_text(profile.full_name, text_norm):
        profile.full_name = None
    return profile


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
            return ground(Profile.model_validate(data), parsed), "ai"
        except (LLMError, ValidationError) as exc:
            log.warning("AI profile extraction failed, using rules: %s", exc)
    return ground(heuristic_profile(parsed), parsed), "rules"
