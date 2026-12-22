"""Plain-language checks for the setup values on Render. Never returns secrets."""

import logging

import psycopg
from psycopg.conninfo import conninfo_to_dict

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


def check_database(url: str | None) -> dict[str, object]:
    if not url:
        return {"status": "missing", "hint": "Add DATABASE_URL on Render."}
    try:
        with repo.connect(url, connect_timeout=10) as conn:
            row = conn.execute(
                "select to_regclass('public.tracks') is not null as ready"
            ).fetchone()
    except (psycopg.Error, ValueError) as exc:
        log.warning("database check failed: %s", type(exc).__name__)
        return {"status": "error", "hint": database_hint(exc), "address": describe_url(url)}
    if not row["ready"]:
        return {
            "status": "error",
            "hint": "Connected, but the Phase 1 tables are missing. Run 'Apply database "
            "migrations' in GitHub Actions.",
        }
    return {"status": "ok"}


def describe_url(url: str) -> dict[str, object]:
    """The shape of DATABASE_URL, to spot paste mistakes. Never includes the password."""
    problems: list[str] = []
    stripped = url.strip()
    if stripped != url:
        problems.append("There are spaces or a line break before or after the value.")
    if stripped[:1] in "\"'" or stripped[-1:] in "\"'":
        problems.append("Remove the quotes around the value.")
    if "[YOUR-PASSWORD]" in stripped:
        problems.append("[YOUR-PASSWORD] is still in the value: replace it with your DB password.")
    try:
        parts = conninfo_to_dict(stripped.strip("\"'"))
    except (psycopg.Error, ValueError):
        problems.append("The value isn't a valid address. It should start with postgresql://")
        return {"problems": problems}

    user = parts.get("user") or ""
    host = parts.get("host") or ""
    password = parts.get("password") or ""
    if not password:
        problems.append("There is no password in the value.")
    else:
        if password.startswith("[") or password.endswith("]"):
            problems.append("Remove the square brackets around your password.")
        if any(c.isspace() for c in password):
            problems.append("The password contains a space.")
        if not password.isalnum():
            problems.append(
                "The password has symbols. Reset it in Supabase to letters and numbers only."
            )
    if "pooler.supabase.com" in host and "." not in user:
        problems.append(
            "With the Session pooler, the username must look like postgres.<project ref>."
        )
    if host.startswith("db.") and host.endswith(".supabase.co"):
        problems.append("This is the Direct connection address: use the Session pooler one.")
    if "pooler.supabase.com" in host and str(parts.get("port")) == "6543":
        problems.append("Port 6543 is the Transaction pooler: use the Session pooler (port 5432).")
    return {
        "user": user,
        "host": host,
        "port": parts.get("port"),
        "password_length": len(password),
        "problems": problems or ["No paste mistakes found."],
    }
