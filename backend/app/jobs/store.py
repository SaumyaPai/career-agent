"""Database reads and writes for jobs and the tracker. Every per-user query filters by
user_id: the backend's connection bypasses row-level security."""

import json
import uuid
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from app.jobs.model import Job
from app.jobs.scoring import Fit

STARTER_WATCHLIST = json.loads((Path(__file__).parent / "watchlist.json").read_text())
STATUSES = ("saved", "applied", "referral", "interview", "offer", "rejected")
JOB_COLUMNS = (
    "j.id, j.title, j.company, j.location, j.city, j.remote, j.url, j.posted_at, "
    "j.employment_type, j.salary, j.min_years, j.seniority, j.sources, j.first_seen"
)
APP_COLUMNS = (
    "id, job_id, track_id, status, notes, follow_up, resume_version_id, applied_at, "
    "created_at, updated_at"
)


def upsert_jobs(conn: psycopg.Connection, jobs: list[Job]) -> dict[str, tuple[uuid.UUID, bool]]:
    """fingerprint -> (job id, newly added). Known jobs get new sources and a fuller text."""
    out: dict[str, tuple[uuid.UUID, bool]] = {}
    for j in jobs:
        row = conn.execute(
            """
            insert into public.jobs (fingerprint, title, company, location, city, remote,
                description, url, posted_at, employment_type, salary, min_years, seniority,
                sources)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (fingerprint) do update set
                last_seen = now(),
                description = case when char_length(excluded.description)
                    > char_length(coalesce(jobs.description, '')) then excluded.description
                    else jobs.description end,
                url = coalesce(jobs.url, excluded.url),
                salary = coalesce(jobs.salary, excluded.salary),
                min_years = coalesce(excluded.min_years, jobs.min_years),
                seniority = coalesce(jobs.seniority, excluded.seniority),
                posted_at = least(jobs.posted_at, excluded.posted_at),
                sources = (
                    select coalesce(jsonb_agg(distinct e), '[]'::jsonb)
                    from jsonb_array_elements(jobs.sources || excluded.sources) e
                )
            returning id, (xmax = 0) as inserted
            """,
            (
                j.fingerprint, j.title, j.company[:120], j.location, j.city, j.remote,
                j.description, j.url, j.posted_at, j.employment_type, j.salary, j.min_years,
                j.seniority, Jsonb(j.sources),
            ),
        ).fetchone()  # fmt: skip
        out[j.fingerprint] = (row["id"], row["inserted"])
    return out


def upsert_match(
    conn: psycopg.Connection, user_id: uuid.UUID, job_id: uuid.UUID, track_id: Any, fit: Fit
) -> bool:
    """Saves the rule score; returns True if this job is new for this track."""
    row = conn.execute(
        """
        insert into public.job_matches (user_id, job_id, track_id, rule_score, reasons, gaps)
        values (%s, %s, %s, %s, %s, %s)
        on conflict (user_id, job_id, track_id) do update set
            rule_score = excluded.rule_score,
            reasons = case when job_matches.ai_score is null then excluded.reasons
                else job_matches.reasons end,
            gaps = case when job_matches.ai_score is null then excluded.gaps
                else job_matches.gaps end
        returning (xmax = 0) as inserted, ai_score
        """,
        (user_id, job_id, track_id, fit.score, Jsonb(fit.reasons), Jsonb(fit.gaps)),
    ).fetchone()
    return bool(row["inserted"]) or row["ai_score"] is None


def set_ai_fit(
    conn: psycopg.Connection, user_id: uuid.UUID, job_id: uuid.UUID, track_id: Any, fit: Fit
) -> None:
    conn.execute(
        "update public.job_matches set ai_score = %s, reasons = %s, gaps = %s "
        "where user_id = %s and job_id = %s and track_id = %s",
        (fit.score, Jsonb(fit.reasons), Jsonb(fit.gaps), user_id, job_id, track_id),
    )


def job_text(conn: psycopg.Connection, job_id: uuid.UUID) -> dict[str, Any] | None:
    return conn.execute(
        "select id, fingerprint, title, company, location, city, remote, description, url, "
        "posted_at, employment_type, salary, min_years, seniority, sources "
        "from public.jobs where id = %s",
        (job_id,),
    ).fetchone()


def list_matches(
    conn: psycopg.Connection,
    user_id: uuid.UUID,
    *,
    track_id: uuid.UUID | None = None,
    city: str | None = None,
    remote: bool | None = None,
    company: str | None = None,
    days: int | None = None,
    saas: bool = False,
    query: str | None = None,
    include_hidden: bool = False,
) -> list[dict[str, Any]]:
    """One row per job and track, newest first; the API picks each job's best track."""
    where = ["m.user_id = %s"]
    params: list[Any] = [user_id]
    if track_id:
        where.append("m.track_id = %s")
        params.append(track_id)
    if not include_hidden:
        where.append("not m.hidden")
    if city:
        where.append("j.city = %s")
        params.append(city)
    if remote is not None:
        where.append("j.remote = %s")
        params.append(remote)
    if company:
        where.append("j.company ilike %s")
        params.append(f"%{company}%")
    if days:
        where.append("coalesce(j.posted_at, j.first_seen) >= now() - make_interval(days => %s)")
        params.append(days)
    if saas:
        where.append(r"j.description ~* '\m(saas|b2b|software as a service)\M'")
    if query:
        where.append("(j.title ilike %s or j.company ilike %s)")
        params += [f"%{query}%", f"%{query}%"]
    return conn.execute(
        f"""
        select {JOB_COLUMNS}, m.track_id, m.rule_score, m.ai_score, m.reasons, m.gaps,
            m.hidden, m.matched_at, coalesce(m.ai_score, m.rule_score) as fit,
            a.status as application_status
        from public.job_matches m
        join public.jobs j on j.id = m.job_id
        left join public.applications a on a.job_id = j.id and a.user_id = m.user_id
        where {" and ".join(where)}
        order by m.matched_at desc
        limit 2000
        """,
        params,
    ).fetchall()


def job_matches_for(
    conn: psycopg.Connection, user_id: uuid.UUID, job_id: uuid.UUID
) -> list[dict[str, Any]]:
    return conn.execute(
        "select m.track_id, t.name as track_name, m.rule_score, m.ai_score, m.reasons, m.gaps, "
        "coalesce(m.ai_score, m.rule_score) as fit from public.job_matches m "
        "join public.tracks t on t.id = m.track_id "
        "where m.user_id = %s and m.job_id = %s order by fit desc",
        (user_id, job_id),
    ).fetchall()


def hide_job(conn: psycopg.Connection, user_id: uuid.UUID, job_id: uuid.UUID, hidden: bool) -> int:
    return conn.execute(
        "update public.job_matches set hidden = %s where user_id = %s and job_id = %s",
        (hidden, user_id, job_id),
    ).rowcount


# ---- runs ----------------------------------------------------------------------------


def last_run(conn: psycopg.Connection, user_id: uuid.UUID) -> dict[str, Any] | None:
    return conn.execute(
        "select id, started_at, finished_at, stats from public.job_runs where user_id = %s "
        "order by started_at desc limit 1",
        (user_id,),
    ).fetchone()


def source_calls_this_month(conn: psycopg.Connection, source: str, day: Any) -> int:
    row = conn.execute(
        "select coalesce(sum(calls), 0) as n from public.source_usage "
        "where source = %s and day >= date_trunc('month', %s::date)",
        (source, day),
    ).fetchone()
    return int(row["n"])


def add_source_calls(conn: psycopg.Connection, source: str, day: Any, calls: int) -> None:
    conn.execute(
        "insert into public.source_usage (source, day, calls) values (%s, %s, %s) "
        "on conflict (source, day) do update set calls = source_usage.calls + excluded.calls",
        (source, day, calls),
    )


def save_run(conn: psycopg.Connection, user_id: uuid.UUID, started_at: Any, stats: dict) -> None:
    conn.execute(
        "insert into public.job_runs (user_id, started_at, finished_at, stats) "
        "values (%s, %s, now(), %s)",
        (user_id, started_at, Jsonb(stats)),
    )


# ---- watchlist -----------------------------------------------------------------------


def list_watchlist(conn: psycopg.Connection, user_id: uuid.UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "select id, company, ats, slug, active, created_at from public.watchlist "
        "where user_id = %s order by company",
        (user_id,),
    ).fetchall()


def seed_watchlist(conn: psycopg.Connection, user_id: uuid.UUID) -> None:
    """Adds the starter company list once per person."""
    first_time = conn.execute(
        "insert into public.job_settings (user_id, watchlist_seeded_at) values (%s, now()) "
        "on conflict (user_id) do update set watchlist_seeded_at = now() "
        "where job_settings.watchlist_seeded_at is null returning user_id",
        (user_id,),
    ).fetchone()
    if first_time:
        for c in STARTER_WATCHLIST:
            add_watch(conn, user_id, c["company"], c["ats"], c["slug"])


def add_watch(
    conn: psycopg.Connection, user_id: uuid.UUID, company: str, ats: str, slug: str
) -> dict[str, Any] | None:
    return conn.execute(
        "insert into public.watchlist (user_id, company, ats, slug) values (%s, %s, %s, %s) "
        "on conflict (user_id, ats, slug) do nothing "
        "returning id, company, ats, slug, active, created_at",
        (user_id, company, ats, slug),
    ).fetchone()


def update_watch(
    conn: psycopg.Connection, user_id: uuid.UUID, watch_id: uuid.UUID, active: bool
) -> dict[str, Any] | None:
    return conn.execute(
        "update public.watchlist set active = %s where id = %s and user_id = %s "
        "returning id, company, ats, slug, active, created_at",
        (active, watch_id, user_id),
    ).fetchone()


def delete_watch(conn: psycopg.Connection, user_id: uuid.UUID, watch_id: uuid.UUID) -> bool:
    return (
        conn.execute(
            "delete from public.watchlist where id = %s and user_id = %s", (watch_id, user_id)
        ).rowcount
        == 1
    )


# ---- applications (tracker) ----------------------------------------------------------


def list_applications(
    conn: psycopg.Connection, user_id: uuid.UUID, track_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    where, params = "a.user_id = %s", [user_id]
    if track_id:
        where += " and a.track_id = %s"
        params.append(track_id)
    cols = ", ".join(f"a.{c.strip()}" for c in APP_COLUMNS.split(","))
    return conn.execute(
        f"select {cols}, j.title, j.company, j.city, j.remote, j.url, j.location, "
        "t.name as track_name from public.applications a "
        "join public.jobs j on j.id = a.job_id "
        "left join public.tracks t on t.id = a.track_id "
        f"where {where} order by a.follow_up nulls last, a.updated_at desc",
        params,
    ).fetchall()


def get_application(
    conn: psycopg.Connection, user_id: uuid.UUID, app_id: uuid.UUID
) -> dict[str, Any] | None:
    return conn.execute(
        f"select {APP_COLUMNS} from public.applications where id = %s and user_id = %s",
        (app_id, user_id),
    ).fetchone()


def application_for_job(
    conn: psycopg.Connection, user_id: uuid.UUID, job_id: uuid.UUID
) -> dict[str, Any] | None:
    return conn.execute(
        f"select {APP_COLUMNS} from public.applications where job_id = %s and user_id = %s",
        (job_id, user_id),
    ).fetchone()


def create_application(
    conn: psycopg.Connection, user_id: uuid.UUID, values: dict[str, Any]
) -> dict[str, Any] | None:
    """None if this job is already in the tracker."""
    cols = list(values)
    return conn.execute(
        f"insert into public.applications (user_id, {', '.join(cols)}) "
        f"values (%s, {', '.join(['%s'] * len(cols))}) "
        f"on conflict (user_id, job_id) do nothing returning {APP_COLUMNS}",
        (user_id, *values.values()),
    ).fetchone()


def update_application(
    conn: psycopg.Connection, user_id: uuid.UUID, app_id: uuid.UUID, values: dict[str, Any]
) -> dict[str, Any] | None:
    if not values:
        return get_application(conn, user_id, app_id)
    sets = [f"{c} = %s" for c in values]
    if values.get("status") == "applied":
        sets.append("applied_at = coalesce(applied_at, now())")
    return conn.execute(
        f"update public.applications set {', '.join(sets)} where id = %s and user_id = %s "
        f"returning {APP_COLUMNS}",
        (*values.values(), app_id, user_id),
    ).fetchone()


def delete_application(conn: psycopg.Connection, user_id: uuid.UUID, app_id: uuid.UUID) -> bool:
    return (
        conn.execute(
            "delete from public.applications where id = %s and user_id = %s", (app_id, user_id)
        ).rowcount
        == 1
    )
