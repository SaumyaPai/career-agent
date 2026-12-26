"""LinkedIn job search links per track (test T3.8). LinkedIn's API can't search jobs for a
personal app, so these open LinkedIn's own search with the filters set."""

from urllib.parse import urlencode

INDIA_GEO_ID = "102713980"  # LinkedIn's id for India; cities go by name
LOCATION_NAMES = {"Bangalore": "Bengaluru, Karnataka, India", "Delhi NCR": "Delhi, India"}
PAST_WEEK = "r604800"
ENTRY_LEVELS = "1,2"  # internship, entry level


def linkedin_search_url(
    title: str, city: str | None, *, remote: bool = False, entry_level: bool = True
) -> str:
    params: dict[str, str] = {"keywords": title, "f_TPR": PAST_WEEK, "sortBy": "DD"}
    if not city or city == "India":
        params["location"] = "India"
        params["geoId"] = INDIA_GEO_ID
    else:
        params["location"] = LOCATION_NAMES.get(city, f"{city}, India")
    if remote:
        params["f_WT"] = "2"
    if entry_level:
        params["f_E"] = ENTRY_LEVELS
    return "https://www.linkedin.com/jobs/search/?" + urlencode(params)


def track_links(track: dict) -> list[dict]:
    """One link per city in the person's order, plus remote, for the track's main title."""
    title = (track.get("title_synonyms") or [track["name"]])[0]
    entry = (track.get("max_years") or 2) <= 3
    links = [
        {"label": f"{title} · {city}", "url": linkedin_search_url(title, city, entry_level=entry)}
        for city in (track.get("cities") or [])[:4]
    ]
    if track.get("remote_ok"):
        links.append(
            {
                "label": f"{title} · Remote",
                "url": linkedin_search_url(title, "India", remote=True, entry_level=entry),
            }
        )
    return links
