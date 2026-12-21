"""An anonymised profile summary that is safe to send to web search and free-tier AI.

Built from fields, not by asking an AI, so personal details can't slip through.
"""

import re

from app.profile.schema import Profile

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
URL_RE = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+\.(com|in|io|org|net|dev|me|co)(/\S*)?)", re.I)
PHONE_RE = re.compile(r"(\+?\d[\d\s().-]{7,}\d)")


def redact(text: str, terms: list[str]) -> str:
    text = EMAIL_RE.sub("", text)
    text = URL_RE.sub("", text)
    text = PHONE_RE.sub("", text)
    for term in sorted({t for t in terms if t and len(t) > 1}, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(term)}\b", "", text, flags=re.I)
    text = re.sub(r"\s+([,.;])", r"\1", text)
    text = re.sub(r"(,\s*){2,}", ", ", text)
    return re.sub(r"\s{2,}", " ", text).strip(" ,;")


def build_anonymised_summary(profile: Profile) -> str:
    years = profile.years_experience
    parts = []
    if years is not None:
        parts.append(f"Candidate with about {years:g} years of work experience.")
    else:
        parts.append("Early-career candidate.")
    titles = list(dict.fromkeys(e.title for e in profile.experience))[:4]
    if titles:
        parts.append("Roles held: " + ", ".join(titles) + ".")
    if profile.skills:
        parts.append("Skills: " + ", ".join(profile.skills[:20]) + ".")
    degrees = [", ".join(x for x in (e.degree, e.field) if x) for e in profile.education][:2]
    if degrees:
        parts.append("Education: " + "; ".join(degrees) + ".")
    tech = list(dict.fromkeys(t for p in profile.projects for t in p.tech))[:10]
    if tech:
        parts.append("Project work with: " + ", ".join(tech) + ".")

    terms: list[str] = []
    if profile.full_name:
        terms.append(profile.full_name)
        terms.extend(profile.full_name.split())
    terms += [e.company for e in profile.experience]
    terms += [e.institution for e in profile.education]
    terms += [e.location or "" for e in profile.experience]
    return redact(" ".join(parts), terms)
