"""Fit score 0-100 for a job against one track (tests T3.6, T3.7).

Rules first, for every job: title 30, experience 25, skills 25, location 10, industry 5,
freshness 5. Each part adds a plain reason or gap. The AI then re-scores only the best new
jobs, reading the job text and the anonymised profile summary (no name or contacts).
"""

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.ai.llm import LLMError, LLMRouter
from app.jobs.model import Job
from app.jobs.normalize import remote_from_india
from app.studio.keywords import count, stems

log = logging.getLogger(__name__)

TITLE_MIN = 0.6  # below this a job isn't shown for the track
IGNORE = {
    "senior", "sr", "junior", "jr", "associate", "lead", "staff", "principal", "head", "i",
    "ii", "iii", "iv", "the", "of", "and", "for", "a", "an", "in", "at", "with", "to", "remote",
    "hybrid", "intern", "internship", "trainee", "entry", "level", "graduate",
}  # fmt: skip
ABBREVIATIONS = {
    "pm": "product manager", "apm": "product manager", "sde": "software engineer",
    "swe": "software engineer", "ml": "machine learning", "genai": "generative ai",
    "ba": "business analyst", "ux": "user experience", "ui": "user interface",
    "developer": "engineer", "dev": "engineer", "mgr": "manager",
}  # fmt: skip
SAAS_RE = re.compile(
    r"\b(saas|b2b|software as a service|enterprise software|cloud platform)\b", re.I
)


def _title_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9+#]+", title.lower())
    expanded = " ".join(ABBREVIATIONS.get(w, w) for w in words)
    return {stems(w)[0] for w in expanded.split() if w not in IGNORE and stems(w)}


def title_match(job_title: str, synonyms: list[str]) -> float:
    """Best share of a track title's words found in the job title (0 to 1)."""
    job = _title_tokens(job_title)
    best = 0.0
    for syn in synonyms:
        want = _title_tokens(syn)
        if want:
            best = max(best, len(want & job) / len(want))
    return best


@dataclass
class Fit:
    score: int
    reasons: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    title_match: float = 0.0
    place_ok: bool = True


def _experience(job: Job, max_years: float) -> tuple[float, str | None, str | None]:
    """Points out of 25, plus a reason or a gap."""
    s, yrs = job.seniority, job.min_years
    if s == "lead":
        return 0, None, "Leadership role, well above your experience"
    if s == "senior" or (yrs is not None and yrs > max_years + 3):
        need = f"{yrs:g}+ years" if yrs is not None else "senior experience"
        return 3, None, f"Asks for {need}"
    if yrs is not None and yrs > max_years + 1:
        return 8, None, f"Asks for {yrs:g}+ years; a stretch"
    if yrs is not None and yrs > max_years:
        return 16, f"Asks for {yrs:g}+ years, close to yours", None
    if s in ("entry", "intern") or (yrs is not None and yrs <= max_years):
        label = "Internship" if s == "intern" else "Entry-level role"
        return (18 if s == "intern" else 25), f"{label}: fits your experience", None
    if s == "mid":
        return 12, None, "Mid-level role; may want more experience"
    return 17, None, None  # not stated


def _place(job: Job, cities: list[str], remote_ok: bool) -> tuple[float, bool, str | None]:
    if job.city in cities:
        i = cities.index(job.city)
        return max(4.0, 10 - 2 * i), True, f"In {job.city} (your #{i + 1} city)"
    if job.remote and remote_ok and remote_from_india(job.location, job.city):
        return 8, True, "Remote, open to India"
    if job.city == "India":
        return 5, True, "In India (city not given)"
    if not cities:
        return 5, True, None
    return 0, False, None


def rule_fit(job: Job, track: dict, profile_text: str, now: datetime | None = None) -> Fit:
    now = now or datetime.now(UTC)
    reasons: list[str] = []
    gaps: list[str] = []

    tm = title_match(job.title, list(track.get("title_synonyms") or [track["name"]]))
    title_pts = 30 * tm
    if tm >= 0.99:
        reasons.append(f"Title matches {track['name']}")
    elif tm < TITLE_MIN:
        gaps.append(f"Title isn't a {track['name']} role")

    exp_pts, why, gap = _experience(job, float(track.get("max_years") or 2))
    reasons += [why] if why else []
    gaps += [gap] if gap else []

    jd = stems(f"{job.title}\n{job.description}")
    mine = stems(profile_text)
    asked = [k for k in track.get("keywords") or [] if count(k, jd)]
    have = [k for k in asked if count(k, mine)]
    missing = [k for k in asked if k not in have]
    skill_pts = 25 * (len(have) / max(4, len(asked))) if asked else 12
    if have:
        reasons.append("Matches your skills: " + ", ".join(have[:5]))
    if missing:
        gaps.append("Asks for: " + ", ".join(missing[:4]))

    place_pts, place_ok, where = _place(
        job, list(track.get("cities") or []), track.get("remote_ok", True)
    )
    reasons += [where] if where else []

    wants_saas = any("saas" in i.lower() for i in track.get("industries") or [])
    saas = bool(SAAS_RE.search(job.description))
    industry_pts = (5 if saas else 1) if wants_saas else 3
    if wants_saas and saas:
        reasons.append("SaaS company")

    if job.posted_at:
        days = (now - job.posted_at).days
        fresh_pts = 5 if days <= 3 else 3 if days <= 7 else 1 if days <= 14 else 0
    else:
        fresh_pts = 2

    total = title_pts + exp_pts + skill_pts + place_pts + industry_pts + fresh_pts
    # A role far above the person's experience can't rank high, however well it matches.
    cap = {"lead": 30, "senior": 45}.get(job.seniority or "", 100)
    if job.min_years is not None and job.min_years > float(track.get("max_years") or 2) + 3:
        cap = min(cap, 45)
    return Fit(round(min(cap, total)), reasons, gaps, tm, place_ok)


AI_SYSTEM = """You judge how well a job fits a candidate. Reply with one JSON object only:
{"score": 0-100, "reasons": ["..."], "gaps": ["..."]}
- reasons: 2-3 short points on why it fits; gaps: 0-3 short points on what's missing.
- Judge using the role's rubric, the candidate summary and the job text only.
- Seniority matters: a role asking for far more experience than the candidate has scores low.
- Each point under 15 words. No names."""


def ai_fit(job: Job, track: dict, summary: str, llm: LLMRouter) -> Fit | None:
    """None if the AI is unavailable or replies badly; the rule score then stands."""
    if not llm.available or not summary:
        return None
    user = json.dumps(
        {
            "role": track["name"],
            "rubric": track.get("fit_rubric") or [],
            "candidate_summary": summary[:2000],
            "candidate_years_max": track.get("max_years"),
            "job": {
                "title": job.title,
                "company": job.company,
                "location": job.location,
                "description": job.description[:5000],
            },
        }
    )
    try:
        data = llm.complete_json(AI_SYSTEM, user, personal_data=False)
        score = int(round(float(data["score"])))
    except (LLMError, KeyError, TypeError, ValueError) as exc:
        log.warning("AI fit failed: %s", exc)
        return None

    def points(key: str) -> list[str]:
        items = data.get(key) or []
        return [str(x)[:120] for x in items if isinstance(x, str) and x.strip()][:3]

    return Fit(max(0, min(100, score)), points("reasons"), points("gaps"))
