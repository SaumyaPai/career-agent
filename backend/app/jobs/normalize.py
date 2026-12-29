"""Clean-up so the same city, seniority and role read the same from every source
(tests T3.2, T3.3)."""

import hashlib
import html
import re
import unicodedata

from app.jobs.model import Job, Posting

# Spelling variants -> one name. Keys are lowercase, letters and spaces only.
CITY_ALIASES: dict[str, str] = {
    "bangalore": "Bangalore", "bengaluru": "Bangalore", "blr": "Bangalore",
    "bangalore urban": "Bangalore", "bengaluru urban": "Bangalore",
    "mumbai": "Mumbai", "bombay": "Mumbai", "navi mumbai": "Mumbai", "thane": "Mumbai",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad", "secunderabad": "Hyderabad",
    "delhi": "Delhi NCR", "new delhi": "Delhi NCR", "ncr": "Delhi NCR", "delhi ncr": "Delhi NCR",
    "gurgaon": "Delhi NCR", "gurugram": "Delhi NCR", "noida": "Delhi NCR",
    "greater noida": "Delhi NCR", "faridabad": "Delhi NCR", "ghaziabad": "Delhi NCR",
    "pune": "Pune", "chennai": "Chennai", "madras": "Chennai", "kolkata": "Kolkata",
    "calcutta": "Kolkata", "ahmedabad": "Ahmedabad", "jaipur": "Jaipur", "kochi": "Kochi",
    "cochin": "Kochi", "chandigarh": "Chandigarh", "indore": "Indore", "coimbatore": "Coimbatore",
}  # fmt: skip
REMOTE_RE = re.compile(r"\b(remote|work from home|wfh|anywhere)\b", re.I)

SENIOR_RE = re.compile(r"\b(senior|sr\.?|staff|principal)\b", re.I)
LEAD_RE = re.compile(
    r"\b(lead|head|director|vp|vice president|group product manager|gpm|chief)\b", re.I
)
ENTRY_RE = re.compile(
    r"\b(associate|junior|jr\.?|graduate|entry[- ]level|fresher|trainee|apm|new grad)\b", re.I
)
INTERN_RE = re.compile(r"\b(intern|internship)\b", re.I)
# "3+ years", "2-4 years", "minimum of 5 years", "at least 2 yrs"
YEARS_RE = re.compile(
    r"(?:(?:minimum|min\.?|at least)\s+(?:of\s+)?)?(\d{1,2})(?:\.\d)?\s*"
    r"(?:\+|-|–|to)?\s*(?:\d{1,2}\s*)?"
    r"(?:years?|yrs?)(?:\s+of)?(?:\s+\w+){0,4}?\s+(?:experience|exp\b)",
    re.I,
)
# "3+ years" or "2-4 years" asks for experience even without the word "experience".
YEARS_SHORT_RE = re.compile(r"\b(\d{1,2})\s*(?:\+|(?:-|–|to)\s*\d{1,2})\s*(?:years?|yrs?)\b", re.I)
TAG_RE = re.compile(r"<[^>]+>")


def _key(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r" +", " ", re.sub(r"[^a-z ]", " ", text.lower())).strip()


def normalise_city(location: str | None) -> str | None:
    """'Bengaluru, Karnataka, India' -> 'Bangalore'. Unknown places keep their first part."""
    if not location:
        return None
    parts = [p.strip() for p in re.split(r"[,/|;()]| - ", location) if p.strip()]
    for part in parts:
        key = _key(part)
        if key in CITY_ALIASES:
            return CITY_ALIASES[key]
        for alias, city in CITY_ALIASES.items():
            if len(alias) > 3 and re.search(rf"\b{alias}\b", key):
                return city
    if re.search(r"\bindia\b", _key(location)):
        return "India"  # somewhere in India, city not given
    first = parts[0] if parts else ""
    if not first or REMOTE_RE.fullmatch(first.strip()) or _key(first) in {"in", "remote"}:
        return None
    return first[:60]


OPEN_REGION_RE = re.compile(r"\b(india|apac|asia|global|globally|anywhere|worldwide)\b", re.I)
OTHER_PLACE_RE = re.compile(
    r"\b(us|usa|united states|uk|united kingdom|canada|europe|emea|germany|london|new york|"
    r"san francisco|seattle|bay area|singapore|australia|amer|americas|latam)\b",
    re.I,
)


def remote_from_india(location: str | None, city: str | None) -> bool:
    """Remote jobs open to someone in India: India, Asia or worldwide, not 'Remote - US'."""
    if city in CITY_ALIASES.values() or city == "India":
        return True
    loc = location or ""
    if OPEN_REGION_RE.search(loc):
        return True
    return not OTHER_PLACE_RE.search(loc) and not city


def is_remote(location: str | None, title: str, flag: bool = False) -> bool:
    return flag or bool(REMOTE_RE.search(location or "")) or bool(REMOTE_RE.search(title))


def clean_text(text: str | None) -> str:
    """HTML from career boards -> plain text with line breaks kept."""
    if not text:
        return ""
    text = html.unescape(html.unescape(text))
    text = re.sub(r"(?i)<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", text)
    text = re.sub(r"(?i)<\s*li[^>]*>", "\n• ", text)
    text = TAG_RE.sub(" ", text)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()[:30000]


def clean_title(title: str) -> str:
    title = TAG_RE.sub("", html.unescape(title))
    return re.sub(r"\s+", " ", title).strip(" -|")[:200]


def min_years(text: str) -> float | None:
    """The smallest 'N years of experience' asked for, if any."""
    head = text[:6000]
    found = [int(m.group(1)) for r in (YEARS_RE, YEARS_SHORT_RE) for m in r.finditer(head)]
    found = [n for n in found if n <= 25]
    return float(min(found)) if found else None


LEVEL_RE = re.compile(r"\b(?:(i{1,3}|iv|v)|l([1-7])|level\s*([1-7]))\b(?![.\w])", re.I)


def seniority(title: str, years: float | None) -> str | None:
    if INTERN_RE.search(title):
        return "intern"
    if LEAD_RE.search(title):
        return "lead"
    if SENIOR_RE.search(title):
        return "senior"
    if ENTRY_RE.search(title):
        return "entry"
    if m := LEVEL_RE.search(title):  # "Product Manager II", "Engineer L3"
        roman = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}
        level = roman.get((m.group(1) or "").lower()) or int(m.group(2) or m.group(3))
        return "entry" if level == 1 else "mid" if level == 2 else "senior"
    if years is not None:
        return "entry" if years <= 2 else "mid" if years <= 5 else "senior"
    return None


def _company_key(company: str) -> str:
    key = _key(company)
    key = re.sub(
        r"\b(private|pvt|limited|ltd|inc|llc|technologies|technology|india|labs)\b", "", key
    )
    return re.sub(r" +", "", key)


def _title_key(title: str) -> str:
    key = _key(title.replace("Sr.", "Senior").replace("Sr ", "Senior "))
    key = re.sub(
        r"\b(remote|hybrid|onsite|on site|bangalore|bengaluru|mumbai|hyderabad|india)\b", "", key
    )
    return re.sub(r" +", "", key)


def fingerprint(company: str, title: str, city: str | None, remote: bool) -> str:
    place = (city or ("remote" if remote else "")).lower()
    raw = f"{_company_key(company)}|{_title_key(title)}|{place}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def normalise(p: Posting) -> Job:
    title = clean_title(p.title)
    description = clean_text(p.description)
    city = normalise_city(p.location)
    remote = is_remote(p.location, title, p.remote)
    years = min_years(description)
    return Job(
        fingerprint=fingerprint(p.company, title, city, remote),
        title=title,
        company=re.sub(r"\s+", " ", p.company).strip()[:120] or "Unknown",
        location=(p.location or "")[:200] or None,
        city=city,
        remote=remote,
        description=description,
        url=p.url,
        posted_at=p.posted_at,
        employment_type=p.employment_type,
        salary=p.salary,
        min_years=years,
        seniority=seniority(title, years),
        sources=[{"source": p.source, "id": p.external_id, "url": p.url}],
    )


def merge(jobs: list[Job]) -> list[Job]:
    """One job per fingerprint; keep the longest description and every source (T3.3)."""
    by_fp: dict[str, Job] = {}
    for job in jobs:
        have = by_fp.get(job.fingerprint)
        if have is None:
            by_fp[job.fingerprint] = job.model_copy(deep=True)
            continue
        known = {(s["source"], s["id"]) for s in have.sources}
        have.sources += [s for s in job.sources if (s["source"], s["id"]) not in known]
        if len(job.description) > len(have.description):
            have.description = job.description
            have.min_years = job.min_years if job.min_years is not None else have.min_years
        if job.posted_at and (not have.posted_at or job.posted_at < have.posted_at):
            have.posted_at = job.posted_at
        have.url = have.url or job.url
        have.salary = have.salary or job.salary
        have.employment_type = have.employment_type or job.employment_type
        have.seniority = have.seniority or job.seniority
    return list(by_fp.values())
