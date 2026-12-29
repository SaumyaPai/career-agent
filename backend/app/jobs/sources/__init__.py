"""Job sources. Each has a pure `map_*` (recorded response -> Postings, test T3.1) and a
`fetch_*` that calls the API. Fetchers raise on HTTP errors; the pipeline catches them so
one failing source never stops the others (T3.9)."""

from app.jobs.sources.adzuna import fetch_adzuna, map_adzuna
from app.jobs.sources.boards import (
    BOARD_FETCHERS,
    fetch_ashby,
    fetch_greenhouse,
    fetch_lever,
    map_ashby,
    map_greenhouse,
    map_lever,
)
from app.jobs.sources.jsearch import fetch_jsearch, map_jsearch

__all__ = [
    "BOARD_FETCHERS",
    "fetch_adzuna",
    "fetch_ashby",
    "fetch_greenhouse",
    "fetch_jsearch",
    "fetch_lever",
    "map_adzuna",
    "map_ashby",
    "map_greenhouse",
    "map_jsearch",
    "map_lever",
]
