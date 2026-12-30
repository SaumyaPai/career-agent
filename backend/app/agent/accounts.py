"""Invite-only sign-up for friends, capped at MAX_USERS (test T4.7).

Open sign-up is switched off in Supabase; the backend creates accounts through Supabase's
admin API with the secret key, only for a valid unused invite code and while there is room.
The first account (the owner) makes invite codes.
"""

import logging
import secrets
import uuid
from typing import Any

import httpx2 as httpx
import psycopg

log = logging.getLogger(__name__)
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I, easy to type on a phone
MAX_OPEN_INVITES = 30


class SignupError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def is_owner(conn: psycopg.Connection, user_id: uuid.UUID) -> bool:
    row = conn.execute("select id from auth.users order by created_at, id limit 1").fetchone()
    return bool(row) and row["id"] == user_id


def user_count(conn: psycopg.Connection) -> int:
    return int(conn.execute("select count(*) as n from auth.users").fetchone()["n"])


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(8))


def create_invite(conn: psycopg.Connection, owner: uuid.UUID, note: str | None) -> dict:
    open_count = conn.execute(
        "select count(*) as n from public.invites where created_by = %s and used_by is null",
        (owner,),
    ).fetchone()["n"]
    if open_count >= MAX_OPEN_INVITES:
        raise SignupError(409, f"You have {open_count} unused codes. Delete some first.")
    for _ in range(5):
        row = conn.execute(
            "insert into public.invites (code, created_by, note) values (%s, %s, %s) "
            "on conflict (code) do nothing returning code, note, used_at, created_at",
            (new_code(), owner, note),
        ).fetchone()
        if row:
            return row
    raise SignupError(500, "Couldn't make a code. Please try again.")


def list_invites(conn: psycopg.Connection, owner: uuid.UUID) -> list[dict[str, Any]]:
    return conn.execute(
        "select code, note, used_at, created_at, used_by is not null as used "
        "from public.invites where created_by = %s order by created_at desc",
        (owner,),
    ).fetchall()


def delete_invite(conn: psycopg.Connection, owner: uuid.UUID, code: str) -> bool:
    return (
        conn.execute(
            "delete from public.invites where code = %s and created_by = %s and used_by is null",
            (code, owner),
        ).rowcount
        == 1
    )


def _admin_create_user(client: httpx.Client, settings: Any, email: str, password: str) -> str:
    key = settings.supabase_secret_key
    try:
        r = client.post(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/admin/users",
            headers={"apikey": key, "Authorization": f"Bearer {key}"},
            json={"email": email, "password": password, "email_confirm": True},
            timeout=20,
        )
    except httpx.HTTPError as exc:
        raise SignupError(503, "Couldn't reach the sign-in service. Try again.") from exc
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.is_success and body.get("id"):
        return body["id"]
    text = str(body.get("msg") or body.get("message") or body.get("error_description") or "")
    if r.status_code in (400, 409, 422) and "already" in text.lower():
        raise SignupError(409, "An account with this email already exists. Sign in instead.")
    if r.status_code in (400, 422) and "password" in text.lower():
        raise SignupError(400, text[:200])
    if r.status_code in (401, 403):
        log.error("Supabase rejected the secret key (%s)", r.status_code)
        raise SignupError(503, "Sign-up isn't set up correctly yet. Tell the app owner.")
    log.warning("Supabase admin create user answered %s", r.status_code)
    raise SignupError(502, "Couldn't create the account. Please try again.")


def sign_up(
    conn: psycopg.Connection,
    client: httpx.Client,
    settings: Any,
    email: str,
    password: str,
    code: str,
) -> str:
    if not (settings.supabase_secret_key and settings.supabase_url):
        raise SignupError(503, "Sign-up isn't open yet. Ask the app owner.")
    invite = conn.execute(
        "select code, used_by from public.invites where code = %s for update",
        (code.strip().upper(),),
    ).fetchone()
    if invite is None or invite["used_by"] is not None:
        raise SignupError(403, "That invite code isn't valid, or it was already used.")
    if user_count(conn) >= settings.max_users:
        raise SignupError(
            403,
            f"Career agent is full for now ({settings.max_users} people). "
            "Ask the person who invited you to tell you when a spot opens.",
        )
    user_id = _admin_create_user(client, settings, email, password)
    conn.execute(
        "update public.invites set used_by = %s, used_at = now() where code = %s",
        (user_id, invite["code"]),
    )
    conn.commit()
    return user_id
