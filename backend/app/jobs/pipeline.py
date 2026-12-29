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
JSEARCH_EVERY = timedelta(hours=12)  # ~200 free calls a month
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
    jsearch_due: bool,
) -> list[Task]:
    tasks: list[Task] = []
    if settings.adzuna_app_id and settings.adzuna_app_key:
        for q in all_queries(tracks)[:MAX_ADZUNA_CALLS]:
            tasks.append(
                Task(
                    "adzuna",
                    f"{q.title} · {q.city or 'India'}",
                    lambda q=q: fetch_adzuna(
                        client,
                        settings.adzuna_app_id,
                        settings.adzuna_app_key,
                        q.title,
                        q.city,
                        DAYS,
                    ),
                )
            )
    if settings.jsearch_api_key and jsearch_due:
        for t in tracks:
            title = (t.get("title_synonyms") or [t["name"]])[0]
            city = (t.get("cities") or [None])[0]
            tasks.append(
                Task(
                    "jsearch",
                    f"{title} · {city or 'India'}",
                    lambda title=title, city=city: fetch_jsearch(
                        client, settings.jsearch_api_key, title, city, DAYS
                    ),
                )
            )
    for w in watchlist:
        if w["active"] and w["ats"] in BOARD_FETCHERS:
            fetch = BOARD_FETCHERS[w["ats"]]
            tasks.append(
                Task(
                    w["ats"], w["company"], lambda w=w, f=fetch: f(client, w["slug"], w["company"])
                )
            )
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
    now = now or datetime.now(UTC)
    tracks = [t for t in tracks if t.get("active", True)]
    if not tracks:
        raise RefreshError("Add or turn on a job track first.")
    last = store.last_run(conn, user_id)
    if last and now - last["started_at"] < MIN_GAP:
        wait = int((MIN_GAP - (now - last["started_at"])).total_seconds() // 60) + 1
        raise RefreshError(f"Jobs were just refreshed. Try again in {wait} min.")

    store.seed_watchlist(conn, user_id)
    watchlist = store.list_watchlist(conn, user_id)
    last_js = store.last_source_run(conn, user_id, "jsearch")
    jsearch_due = last_js is None or now - last_js >= JSEARCH_EVERY

    tasks = build_tasks(settings, client, tracks, watchlist, jsearch_due)
    postings, source_stats = run_tasks(tasks)

    jobs = fresh(merge([normalise(p) for p in postings]), now)
    matched = match_jobs(jobs, tracks, profile_text, now)
    ids = store.upsert_jobs(conn, list({j.fingerprint: j for j, _, _ in matched}.values()))

    new_for_ai = []
    for job, track, fit in matched:
        job_id, _ = ids[job.fingerprint]
        if store.upsert_match(conn, user_id, job_id, track["id"], fit):
            new_for_ai.append((fit.score, job_id, job, track))
    conn.commit()

    ai_done = 0
    for _, job_id, job, track in sorted(new_for_ai, key=lambda x: -x[0])[:AI_PER_RUN]:
        fit = ai_fit(job, track, summary, llm)
        if fit is None:
            break  # AI unavailable or rate-limited: keep the rule scores
        store.set_ai_fit(conn, user_id, job_id, track["id"], fit)
        ai_done += 1

    stats = {
        "sources": source_stats,
        "fetched": len(postings),
        "unique": len(jobs),
        "matched": len({j.fingerprint for j, _, _ in matched}),
        "new": sum(1 for fp, (_, inserted) in ids.items() if inserted),
        "ai_scored": ai_done,
        "jsearch_skipped": bool(settings.jsearch_api_key) and not jsearch_due,
    }
    store.save_run(conn, user_id, now, stats)
    conn.commit()
    return stats
