"""Adzuna (free key): https://developer.adzuna.com. India endpoint: /jobs/in/search."""

import httpx2 as httpx

from app.jobs.model import Posting
from app.jobs.sources.util import parse_time, salary_text

URL = "https://api.adzuna.com/v1/api/jobs/in/search/1"


def map_adzuna(data: dict) -> list[Posting]:
    out = []
    for r in data.get("results") or []:
        if not r.get("id") or not r.get("title"):
            continue
        out.append(
            Posting(
                source="adzuna",
                external_id=str(r["id"]),
                title=r["title"],
                company=(r.get("company") or {}).get("display_name") or "Unknown",
                location=(r.get("location") or {}).get("display_name"),
                description=r.get("description") or "",
                url=r.get("redirect_url"),
                posted_at=parse_time(r.get("created")),
                employment_type=r.get("contract_time"),
                salary=salary_text(r.get("salary_min"), r.get("salary_max"))
                if r.get("salary_is_predicted") in (None, "0", 0)
                else None,
            )
        )
    return out


def fetch_adzuna(
    client: httpx.Client, app_id: str, app_key: str, title: str, city: str | None, days: int
) -> list[Posting]:
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "what": title,
        "max_days_old": days,
        "results_per_page": 50,
        "sort_by": "date",
        "content-type": "application/json",
    }
    if city:
        params["where"] = city
    resp = client.get(URL, params=params, timeout=20)
    resp.raise_for_status()
    return map_adzuna(resp.json())
