"""JSearch on RapidAPI (free plan, ~200 calls a month): Google for Jobs listings,
which include many LinkedIn and Naukri posts."""

import httpx2 as httpx

from app.jobs.model import Posting
from app.jobs.sources.util import parse_time, salary_text

URL = "https://jsearch.p.rapidapi.com/search"
HOST = "jsearch.p.rapidapi.com"


def map_jsearch(data: dict) -> list[Posting]:
    out = []
    for r in data.get("data") or []:
        if not r.get("job_id") or not r.get("job_title"):
            continue
        place = ", ".join(
            p for p in (r.get("job_city"), r.get("job_state"), r.get("job_country")) if p
        )
        out.append(
            Posting(
                source="jsearch",
                external_id=str(r["job_id"]),
                title=r["job_title"],
                company=r.get("employer_name") or "Unknown",
                location=place or None,
                remote=bool(r.get("job_is_remote")),
                description=r.get("job_description") or "",
                url=r.get("job_apply_link") or r.get("job_google_link"),
                posted_at=parse_time(r.get("job_posted_at_datetime_utc")),
                employment_type=(r.get("job_employment_type") or "").lower() or None,
                salary=salary_text(
                    r.get("job_min_salary"), r.get("job_max_salary"), r.get("job_salary_currency")
                ),
            )
        )
    return out


def fetch_jsearch(
    client: httpx.Client, api_key: str, title: str, city: str | None, days: int
) -> list[Posting]:
    where = f"{city}, India" if city else "India"
    params = {
        "query": f"{title} in {where}",
        "page": 1,
        "num_pages": 1,
        "country": "in",
        "date_posted": "3days" if days <= 3 else "week" if days <= 7 else "month",
    }
    headers = {"X-RapidAPI-Key": api_key, "X-RapidAPI-Host": HOST}
    resp = client.get(URL, params=params, headers=headers, timeout=25)
    resp.raise_for_status()
    return map_jsearch(resp.json())
