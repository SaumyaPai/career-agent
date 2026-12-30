"""The morning run (tests T4.2, T4.3, T4.8).

Every hour the scheduled job calls /internal/run. People whose digest hour has come (in
their own time zone) and who have no digest yet today are 'due'. Their tracks and companies
are fetched together, each source once; then each person's matches are scored, their digest
is built and sent. A second run the same day finds nobody due, and a job is only ever in one
digest, so nothing repeats.
"""

import logging
import uuid
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx2 as httpx
import psycopg
from psycopg.types.json import Jsonb

from app import repo
from app.agent import digest as dg
from app.agent.email import email_available, send_email
from app.agent.push import push_to_user
from app.ai.llm import LLMRouter
from app.jobs import store
from app.jobs.pipeline import collect, score_for_user

log = logging.getLogger(__name__)
DEFAULT_HOUR = 7
DEFAULT_TZ = "Asia/Kolkata"
AI_PER_USER = 5  # AI scores per person per morning, to stay inside Groq's free limits
ADZUNA_PER_RUN = 40


def local_now(now: datetime, tz: str) -> datetime:
    try:
        return now.astimezone(ZoneInfo(tz))
    except (ZoneInfoNotFoundError, ValueError):
        return now.astimezone(ZoneInfo(DEFAULT_TZ))


def people(conn: psycopg.Connection, only: uuid.UUID | None = None) -> list[dict[str, Any]]:
    """Everyone with an active track, with their digest settings (defaults if never set)."""
    where = "where u.id = %s" if only else ""
    return conn.execute(
        f"""
        select u.id as user_id, u.email,
            coalesce(s.digest_hour, {DEFAULT_HOUR}) as digest_hour,
            coalesce(s.timezone, '{DEFAULT_TZ}') as timezone,
            coalesce(s.push_enabled, true) as push_enabled,
            coalesce(s.email_enabled, false) as email_enabled,
            coalesce(s.paused, false) as paused
        from auth.users u
        join (select distinct user_id from public.tracks where active) t on t.user_id = u.id
        left join public.notification_settings s on s.user_id = u.id
        {where}
        order by u.created_at
        """,
        (only,) if only else (),
    ).fetchall()


def has_digest(conn: psycopg.Connection, user_id: uuid.UUID, day: date) -> bool:
    return bool(
        conn.execute(
            "select 1 from public.digests where user_id = %s and digest_date = %s",
            (user_id, day),
        ).fetchone()
    )


def due(conn: psycopg.Connection, now: datetime) -> list[dict[str, Any]]:
    """People whose hour has come today and who have no digest yet. A late or missed hourly
    run is caught up by the next one."""
    out = []
    for p in people(conn):
        local = local_now(now, p["timezone"])
        if p["paused"] or local.hour < p["digest_hour"]:
            continue
        if not has_digest(conn, p["user_id"], local.date()):
            out.append({**p, "day": local.date()})
    return out


def _digest_inputs(conn: psycopg.Connection, user_id: uuid.UUID, day: date, track_ids: list):
    matches = conn.execute(
        """
        select m.job_id, m.track_id, coalesce(m.ai_score, m.rule_score) as fit, m.reasons,
            j.title, j.company, j.city, j.remote, j.location, j.url
        from public.job_matches m join public.jobs j on j.id = m.job_id
        where m.user_id = %s and m.digested_at is null and not m.hidden
            and m.track_id = any(%s)
        order by fit desc limit 300
        """,
        (user_id, track_ids),
    ).fetchall()
    follow_ups = conn.execute(
        """
        select a.id, a.job_id, a.status, a.follow_up, j.title, j.company
        from public.applications a join public.jobs j on j.id = a.job_id
        where a.user_id = %s and a.follow_up <= %s and a.status not in ('offer', 'rejected')
        order by a.follow_up limit 10
        """,
        (user_id, day),
    ).fetchall()
    return matches, follow_ups


def save_digest(
    conn: psycopg.Connection, user_id: uuid.UUID, day: date, tracks: list[dict]
) -> dict | None:
    """Builds and stores today's digest; None if there already is one (no duplicates)."""
    active = [t for t in tracks if t["active"]]
    matches, follow_ups = _digest_inputs(conn, user_id, day, [t["id"] for t in active])
    content = dg.compose(day, active, matches, follow_ups)
    row = conn.execute(
        "insert into public.digests (user_id, digest_date, content) values (%s, %s, %s) "
        "on conflict (user_id, digest_date) do nothing returning id",
        (user_id, day, Jsonb(content)),
    ).fetchone()
    if row is None:
        conn.rollback()
        return None
    job_ids = [j["id"] for t in content["tracks"] for j in t["jobs"]]
    if job_ids:
        conn.execute(
            "update public.job_matches set digested_at = now() "
            "where user_id = %s and job_id = any(%s::uuid[])",
            (user_id, job_ids),
        )
    conn.commit()
    return {"id": row["id"], **content}


def deliver(
    conn: psycopg.Connection,
    client: httpx.Client,
    settings: Any,
    person: dict,
    content: dict,
) -> dict:
    sent: dict[str, Any] = {}
    if person["push_enabled"]:
        message = dg.push_message(content, settings.app_url)
        sent["push"] = push_to_user(conn, client, person["user_id"], message, settings.app_url)
    if person["email_enabled"] and email_available(settings):
        sent["email"] = send_email(
            client, settings, person["email"], dg.email_message(content, settings.app_url)
        )
    conn.execute("update public.digests set sent = %s where id = %s", (Jsonb(sent), content["id"]))
    conn.commit()
    return sent


def _profile_texts(conn: psycopg.Connection, user_id: uuid.UUID) -> tuple[str, str]:
    profile = repo.get_profile(conn, user_id) or {}
    raw_text, _ = repo.latest_resume_source(conn, user_id)
    skills = " ".join(profile.get("skills") or [])
    return f"{skills}\n{raw_text or ''}", profile.get("anonymised_summary") or ""


def run(
    conn: psycopg.Connection,
    settings: Any,
    llm: LLMRouter,
    client: httpx.Client,
    *,
    now: datetime | None = None,
    who: list[dict] | None = None,
) -> dict:
    """One scheduled run. `who` overrides the due list (the 'Run now' button)."""
    now = now or datetime.now(UTC)
    started = now
    people_due = who if who is not None else due(conn, now)
    stats: dict[str, Any] = {"due": len(people_due), "digests": 0, "push": 0, "email": 0}
    stats["errors"] = 0
    if not people_due:
        _log_run(conn, started, stats)
        return stats

    plans = []
    all_tracks: list[dict] = []
    watchlist: list[dict] = []
    for p in people_due:
        tracks = [t for t in repo.list_tracks(conn, p["user_id"]) if t["active"]]
        store.seed_watchlist(conn, p["user_id"])
        watchlist += store.list_watchlist(conn, p["user_id"])
        all_tracks += tracks
        plans.append((p, tracks))
    conn.commit()

    got = collect(conn, settings, client, all_tracks, watchlist, now, adzuna_limit=ADZUNA_PER_RUN)
    stats["sources"] = got.sources
    stats["fetched"] = got.fetched
    errors = 0
    for p, tracks in plans:
        uid = p["user_id"]
        try:
            text, summary = _profile_texts(conn, uid)
            scored = score_for_user(
                conn, uid, got.jobs, tracks, text, summary, llm, now, ai_limit=AI_PER_USER
            )
            run_stats = {"sources": got.sources, "fetched": got.fetched}
            run_stats.update(unique=len(got.jobs), daily=True, **scored)
            store.save_run(conn, uid, now, run_stats)
            conn.commit()
            content = save_digest(conn, uid, p["day"], tracks)
            if content is None:
                continue
            stats["digests"] += 1
            sent = deliver(conn, client, settings, p, content)
            stats["push"] += (sent.get("push") or {}).get("sent", 0)
            stats["email"] += 1 if sent.get("email") else 0
        except Exception:  # one person's problem doesn't stop the others
            conn.rollback()
            errors += 1
            log.exception("daily run failed for one user")
    stats["errors"] = errors
    _log_run(conn, started, stats)
    return stats


def _log_run(conn: psycopg.Connection, started: datetime, stats: dict) -> None:
    conn.execute(
        "insert into public.agent_runs (started_at, finished_at, stats) values (%s, now(), %s)",
        (started, Jsonb(stats)),
    )
    conn.commit()


def run_for(
    conn: psycopg.Connection,
    settings: Any,
    llm: LLMRouter,
    client: httpx.Client,
    user_id: uuid.UUID,
    now: datetime | None = None,
) -> dict | None:
    """'Run now' from Settings: today's digest for one person, whatever the hour."""
    now = now or datetime.now(UTC)
    found = people(conn, user_id)
    if not found:
        return None
    person = found[0]
    person["day"] = local_now(now, person["timezone"]).date()
    if not has_digest(conn, user_id, person["day"]):
        run(conn, settings, llm, client, now=now, who=[person])
    return latest_digest(conn, user_id)


def latest_digest(conn: psycopg.Connection, user_id: uuid.UUID) -> dict | None:
    return conn.execute(
        "select id, digest_date, content, sent, created_at from public.digests "
        "where user_id = %s order by digest_date desc limit 1",
        (user_id,),
    ).fetchone()
