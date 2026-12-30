"""One refresh: fetch every source in parallel, clean, merge, score per track, save.

A source that times out or is rate-limited is logged in the run's stats and skipped; the
others' jobs are still saved (test T3.9). Errors are stored as short codes, never URLs,
because Adzuna's key travels in its URL.
"""

import logging
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2 as httpx
import psycopg

from app.ai.llm import LLMRouter
from app.jobs import store
from app.jobs.model import Job, Posting
from app.jobs.normalize import merge, normalise
from app.jobs.queries import all_queries
from app.jobs.scoring import TITLE_MIN, ai_fit, rule_fit
from app.jobs.sources import BOARD_FETCHERS, fetch_adzuna, fetch_jsearch

log = logging.getLogger(__name__)

DAYS = 14  # how far back to look
AI_PER_RUN = 15  # AI scores per refresh, to stay inside free limits
MAX_ADZUNA_CALLS = 24
JSEARCH_MONTHLY = 180  # free plan ~200 calls a month, for everyone together
JSEARCH_PER_RUN = 6
MIN_GAP = timedelta(minutes=10)


class RefreshError(Exception):
    pass


@dataclass
class Task:
    source: str
    label: str
    run: Callable[[], list[Posting]]


@dataclass
class SourceStats:
    calls: int = 0
    jobs: int = 0
    errors: list[str] = field(default_factory=list)


def _error_code(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return {429: "rate limited (429)", 401: "key rejected (401)", 403: "key rejected (403)",
                404: "not found (404)"}.get(code, f"error {code}")  # fmt: skip
    if isinstance(exc, httpx.TimeoutException):
        return "timed out"
    if isinstance(exc, httpx.HTTPError):
        return "couldn't connect"
    return "bad response"


def run_tasks(tasks: list[Task], workers: int = 8) -> tuple[list[Posting], dict[str, dict]]:
    stats: dict[str, SourceStats] = {}

    def one(task: Task) -> tuple[Task, list[Posting] | Exception]:
        try:
            return task, task.run()
        except Exception as exc:  # each source is independent
            return task, exc

    postings: list[Posting] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for task, result in pool.map(one, tasks):
            s = stats.setdefault(task.source, SourceStats())
            s.calls += 1
            if isinstance(result, Exception):
                code = _error_code(result)
                log.warning("Job source %s (%s) failed: %s", task.source, task.label, code)
                if len(s.errors) < 5:
                    s.errors.append(f"{task.label}: {code}")
            else:
                s.jobs += len(result)
                postings += result
    return postings, {k: vars(v) for k, v in stats.items()}


def build_tasks(
    settings: Any,
    client: httpx.Client,
    tracks: list[dict],
    watchlist: list[dict],
    jsearch_limit: int,
    adzuna_limit: int = MAX_ADZUNA_CALLS,
) -> list[Task]:
    """Searches for these tracks and career pages. The same search or company is asked once,
    even when several people's tracks want it (test T4.8)."""
    tasks: list[Task] = []
    app_id, app_key = settings.adzuna_app_id, settings.adzuna_app_key
    if app_id and app_key:
        for q in all_queries(tracks)[:adzuna_limit]:
            tasks.append(
                Task(
                    "adzuna",
                    f"{q.title} · {q.city or 'India'}",
                    lambda q=q: fetch_adzuna(client, app_id, app_key, q.title, q.city, DAYS),
                )
            )
    if settings.jsearch_api_key and jsearch_limit > 0:
        seen: set[tuple[str, str | None]] = set()
        for t in tracks:
            if not t.get("active", True):
                continue
            title = (t.get("title_synonyms") or [t["name"]])[0]
            city = (t.get("cities") or [None])[0]
            if (title.lower(), city) in seen or len(seen) >= jsearch_limit:
                continue
            seen.add((title.lower(), city))
            tasks.append(
                Task(
                    "jsearch",
                    f"{title} · {city or 'India'}",
                    lambda title=title, city=city: fetch_jsearch(
                        client, settings.jsearch_api_key, title, city, DAYS
                    ),
                )
            )
    boards: set[tuple[str, str]] = set()
    for w in watchlist:
        key = (w["ats"], w["slug"].lower())
        if w["active"] and w["ats"] in BOARD_FETCHERS and key not in boards:
            boards.add(key)
            fetch = BOARD_FETCHERS[w["ats"]]
            run = lambda w=w, f=fetch: f(client, w["slug"], w["company"])  # noqa: E731
            tasks.append(Task(w["ats"], w["company"], run))
    return tasks


def fresh(jobs: list[Job], now: datetime) -> list[Job]:
    cutoff = now - timedelta(days=DAYS)
    return [j for j in jobs if j.posted_at is None or j.posted_at >= cutoff]


def match_jobs(
    jobs: list[Job], tracks: list[dict], profile_text: str, now: datetime
) -> list[tuple[Job, dict, Any]]:
    """(job, track, fit) for every job that suits a track by title and place."""
    out = []
    for job in jobs:
        for track in tracks:
            fit = rule_fit(job, track, profile_text, now)
            if fit.title_match >= TITLE_MIN and fit.place_ok:
                out.append((job, track, fit))
    return out


def jsearch_allowance(conn: psycopg.Connection, now: datetime) -> int:
    """JSearch's free plan is ~200 calls a month for the whole app, shared by everyone."""
    used = store.source_calls_this_month(conn, "jsearch", now.date())
    return max(0, min(JSEARCH_PER_RUN, JSEARCH_MONTHLY - used))


@dataclass
class Collected:
    jobs: list[Job]
    fetched: int
    sources: dict[str, dict]


def collect(
    conn: psycopg.Connection,
    settings: Any,
    client: httpx.Client,
    tracks: list[dict],
    watchlist: list[dict],
    now: datetime,
    adzuna_limit: int = MAX_ADZUNA_CALLS,
) -> Collected:
    """Fetches every source once for all these tracks; cleans and merges the jobs."""
    tasks = build_tasks(
        settings, client, tracks, watchlist, jsearch_allowance(conn, now), adzuna_limit
    )
    postings, sources = run_tasks(tasks)
    if calls := sources.get("jsearch", {}).get("calls"):
        store.add_source_calls(conn, "jsearch", now.date(), calls)
        conn.commit()
    return Collected(fresh(merge([normalise(p) for p in postings]), now), len(postings), sources)


def score_for_user(
    conn: psycopg.Connection,
    user_id: uuid.UUID,
    jobs: list[Job],
    tracks: list[dict],
    profile_text: str,
    summary: str,
    llm: LLMRouter,
    now: datetime,
    ai_limit: int = AI_PER_RUN,
) -> dict:
    """Saves this person's matches among the fetched jobs; AI checks the best new ones."""
    tracks = [t for t in tracks if t.get("active", True)]
    matched = match_jobs(jobs, tracks, profile_text, now)
    ids = store.upsert_jobs(conn, list({j.fingerprint: j for j, _, _ in matched}.values()))
    new_for_ai = []
    for job, track, fit in matched:
        job_id, _ = ids[job.fingerprint]
        if store.upsert_match(conn, user_id, job_id, track["id"], fit):
            new_for_ai.append((fit.score, job_id, job, track))
    conn.commit()

    ai_done = 0
    for _, job_id, job, track in sorted(new_for_ai, key=lambda x: -x[0])[:ai_limit]:
        fit = ai_fit(job, track, summary, llm)
        if fit is None:
            break  # AI unavailable or rate-limited: keep the rule scores
        store.set_ai_fit(conn, user_id, job_id, track["id"], fit)
        ai_done += 1
    conn.commit()
    return {
        "matched": len({j.fingerprint for j, _, _ in matched}),
        "new": sum(1 for _, inserted in ids.values() if inserted),
        "ai_scored": ai_done,
    }


def refresh(
    conn: psycopg.Connection,
    user_id: uuid.UUID,
    settings: Any,
    llm: LLMRouter,
    client: httpx.Client,
    *,
    tracks: list[dict],
    profile_text: str,
    summary: str,
    now: datetime | None = None,
) -> dict:
    """The Refresh jobs button: one person's tracks and companies."""
    now = now or datetime.now(UTC)
    tracks = [t for t in tracks if t.get("active", True)]
    if not tracks:
        raise RefreshError("Add or turn on a job track first.")
    last = store.last_run(conn, user_id)
    if last and now - last["started_at"] < MIN_GAP:
        wait = int((MIN_GAP - (now - last["started_at"])).total_seconds() // 60) + 1
        raise RefreshError(f"Jobs were just refreshed. Try again in {wait} min.")

    store.seed_watchlist(conn, user_id)
    got = collect(conn, settings, client, tracks, store.list_watchlist(conn, user_id), now)
    scored = score_for_user(conn, user_id, got.jobs, tracks, profile_text, summary, llm, now)
    stats = {"sources": got.sources, "fetched": got.fetched, "unique": len(got.jobs), **scored}
    store.save_run(conn, user_id, now, stats)
    conn.commit()
    return stats
