"""Plain-language checks for the setup values on Render. Never returns secrets."""

import logging

import psycopg

from app import repo

log = logging.getLogger(__name__)

# (text in psycopg's message, what the person should fix)
DB_HINTS = [
    (
        "password authentication failed",
        "The database password in DATABASE_URL is wrong. Replace [YOUR-PASSWORD] with your "
        "DB password (no square brackets).",
    ),
    (
        "tenant or user not found",
        "The username or region in DATABASE_URL doesn't match your project. Copy the Session "
        "pooler address again from Supabase > Connect.",
    ),
    (
        "could not translate host name",
        "The address in DATABASE_URL is wrong. Copy the Session pooler address again from "
        "Supabase > Connect.",
    ),
    (
        "network is unreachable",
        "Render can't reach this address. Use the Session pooler address, not Direct connection.",
    ),
    (
        "invalid dsn",
        "DATABASE_URL isn't a valid address. If your password has symbols like @ # / ? %, "
        "reset it to letters and numbers only.",
    ),
    (
        "invalid connection option",
        "DATABASE_URL isn't a valid address. It should start with postgresql://",
    ),
    (
        'missing "="',
        "DATABASE_URL isn't a valid address. It should start with postgresql://",
    ),
    (
        "timeout",
        "The database didn't answer in time. Check the Session pooler address, and that the "
        "Supabase project isn't paused.",
    ),
]

GENERIC_DB_HINT = (
    "Can't connect to the database. Check DATABASE_URL on Render: it should be the Supabase "
    "Session pooler address with your DB password in it."
)


def database_hint(exc: Exception) -> str:
    message = str(exc).lower()
    for needle, hint in DB_HINTS:
        if needle in message:
            return hint
    return GENERIC_DB_HINT


def check_database(url: str | None) -> dict[str, str]:
    if not url:
        return {"status": "missing", "hint": "Add DATABASE_URL on Render."}
    try:
        with repo.connect(url, connect_timeout=10) as conn:
            row = conn.execute(
                "select to_regclass('public.tracks') is not null as ready"
            ).fetchone()
    except (psycopg.Error, ValueError) as exc:
        log.warning("database check failed: %s", type(exc).__name__)
        return {"status": "error", "hint": database_hint(exc)}
    if not row["ready"]:
        return {
            "status": "error",
            "hint": "Connected, but the Phase 1 tables are missing. Run 'Apply database "
            "migrations' in GitHub Actions.",
        }
    return {"status": "ok"}
