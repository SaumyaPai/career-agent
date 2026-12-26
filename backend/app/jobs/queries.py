"""Searches to run for each active track (test T3.4): only that track's titles and cities."""

from dataclasses import dataclass

MAX_TITLES = 3
MAX_CITIES = 3


@dataclass(frozen=True)
class SearchQuery:
    track_id: str
    title: str
    city: str | None  # None means all of India (used for remote roles)


def track_queries(track: dict) -> list[SearchQuery]:
    titles = list(dict.fromkeys(track.get("title_synonyms") or [track["name"]]))[:MAX_TITLES]
    cities: list[str | None] = list(track.get("cities") or [])[:MAX_CITIES]
    if track.get("remote_ok") or not cities:
        cities.append(None)
    return [SearchQuery(str(track["id"]), t, c) for t in titles for c in cities]


def all_queries(tracks: list[dict]) -> list[SearchQuery]:
    """Every active track's searches; the same title and city is searched once."""
    seen: set[tuple[str, str | None]] = set()
    out = []
    for track in tracks:
        if not track.get("active", True):
            continue
        for q in track_queries(track):
            key = (q.title.lower(), q.city)
            if key not in seen:
                seen.add(key)
                out.append(q)
    return out
