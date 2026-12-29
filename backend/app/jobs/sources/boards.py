"""Public career boards: no key needed. The company name comes from the watchlist."""

from collections.abc import Callable

import httpx2 as httpx

from app.jobs.model import Posting
from app.jobs.sources.util import parse_time


def map_greenhouse(data: dict, company: str) -> list[Posting]:
    out = []
    for r in data.get("jobs") or []:
        if not r.get("id") or not r.get("title"):
            continue
        out.append(
            Posting(
                source="greenhouse",
                external_id=str(r["id"]),
                title=r["title"],
                company=company,
                location=(r.get("location") or {}).get("name"),
                description=r.get("content") or "",
                url=r.get("absolute_url"),
                posted_at=parse_time(r.get("first_published") or r.get("updated_at")),
            )
        )
    return out


def map_lever(data: list, company: str) -> list[Posting]:
    out = []
    for r in data or []:
        if not isinstance(r, dict) or not r.get("id") or not r.get("text"):
            continue
        cats = r.get("categories") or {}
        lists = "\n".join(
            f"{x.get('text', '')}\n{x.get('content', '')}" for x in r.get("lists") or []
        )
        places = [cats.get("location"), *(cats.get("allLocations") or [])]
        out.append(
            Posting(
                source="lever",
                external_id=str(r["id"]),
                title=r["text"],
                company=company,
                location=" / ".join(dict.fromkeys(p for p in places if p)) or None,
                remote=r.get("workplaceType") == "remote",
                description=f"{r.get('descriptionPlain') or r.get('description') or ''}\n{lists}",
                url=r.get("hostedUrl") or r.get("applyUrl"),
                posted_at=parse_time(r.get("createdAt")),
                employment_type=(cats.get("commitment") or "").lower() or None,
            )
        )
    return out


def map_ashby(data: dict, company: str) -> list[Posting]:
    out = []
    for r in data.get("jobs") or []:
        if not r.get("id") or not r.get("title") or r.get("isListed") is False:
            continue
        places = [
            r.get("location"),
            *[x.get("location") for x in r.get("secondaryLocations") or []],
        ]
        comp = r.get("compensation") or {}
        out.append(
            Posting(
                source="ashby",
                external_id=str(r["id"]),
                title=r["title"],
                company=company,
                location=" / ".join(dict.fromkeys(p for p in places if p)) or None,
                remote=bool(r.get("isRemote")) or r.get("workplaceType") == "Remote",
                description=r.get("descriptionPlain") or r.get("descriptionHtml") or "",
                url=r.get("jobUrl") or r.get("applyUrl"),
                posted_at=parse_time(r.get("publishedAt")),
                employment_type=(r.get("employmentType") or "").lower() or None,
                salary=comp.get("compensationTierSummary"),
            )
        )
    return out


def fetch_greenhouse(client: httpx.Client, slug: str, company: str) -> list[Posting]:
    resp = client.get(
        f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
        params={"content": "true"},
        timeout=30,
    )
    resp.raise_for_status()
    return map_greenhouse(resp.json(), company)


def fetch_lever(client: httpx.Client, slug: str, company: str) -> list[Posting]:
    resp = client.get(
        f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"}, timeout=30
    )
    resp.raise_for_status()
    return map_lever(resp.json(), company)


def fetch_ashby(client: httpx.Client, slug: str, company: str) -> list[Posting]:
    resp = client.get(
        f"https://api.ashbyhq.com/posting-api/job-board/{slug}",
        params={"includeCompensation": "true"},
        timeout=30,
    )
    resp.raise_for_status()
    return map_ashby(resp.json(), company)


BOARD_FETCHERS: dict[str, Callable[[httpx.Client, str, str], list[Posting]]] = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
}
