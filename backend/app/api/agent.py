"""Daily agent endpoints: the scheduled run, digest, settings, push, invites and sign-up."""

import hmac
import re
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from app.agent import accounts, daily
from app.agent.email import email_available
from app.agent.push import allowed_endpoint, public_key, push_to_user, signing_key
from app.api.routes import DbDep, LlmDep, UserDep, db

router = APIRouter()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---- the scheduled run -----------------------------------------------------------------


@router.post("/internal/run")
def scheduled_run(
    request: Request,
    ai: LlmDep,
    x_cron_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Called every hour by GitHub Actions. Needs the shared secret (test T4.1)."""
    settings = request.app.state.settings
    if not settings.cron_secret:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "CRON_SECRET is not set.")
    if not x_cron_secret or not hmac.compare_digest(x_cron_secret, settings.cron_secret):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong or missing secret.")
    connection = db(request)  # opened only after the secret is checked
    conn = next(connection)
    try:
        with request.app.state.http_client() as client:
            return daily.run(conn, settings, ai, client)
    finally:
        connection.close()


# ---- digest ------------------------------------------------------------------------------


@router.get("/me/digest")
def get_digest(user: UserDep, conn: DbDep) -> dict[str, Any] | None:
    return daily.latest_digest(conn, user.id)


@router.post("/me/digest/run")
def run_now(user: UserDep, conn: DbDep, ai: LlmDep, request: Request) -> dict[str, Any] | None:
    """Builds today's digest now (if there isn't one yet) and sends it."""
    with request.app.state.http_client() as client:
        result = daily.run_for(conn, request.app.state.settings, ai, client, user.id)
    if result is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Add or turn on a job track first.")
    return result


# ---- settings ------------------------------------------------------------------------------


class SettingsBody(BaseModel):
    digest_hour: int = Field(ge=0, le=23)
    timezone: str = Field(max_length=64)
    push_enabled: bool
    email_enabled: bool
    paused: bool = False

    @field_validator("timezone")
    @classmethod
    def real_zone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Unknown time zone") from exc
        return v


def _settings_view(conn, user_id, settings) -> dict[str, Any]:
    row = conn.execute(
        "select digest_hour, timezone, push_enabled, email_enabled, paused "
        "from public.notification_settings where user_id = %s",
        (user_id,),
    ).fetchone() or {
        "digest_hour": daily.DEFAULT_HOUR,
        "timezone": daily.DEFAULT_TZ,
        "push_enabled": True,
        "email_enabled": False,
        "paused": False,
    }
    devices = conn.execute(
        "select count(*) as n from public.push_subscriptions where user_id = %s", (user_id,)
    ).fetchone()["n"]
    return {
        **row,
        "push_devices": devices,
        "email_available": email_available(settings),
        "is_owner": accounts.is_owner(conn, user_id),
    }


@router.get("/me/settings")
def get_settings(user: UserDep, conn: DbDep, request: Request) -> dict[str, Any]:
    return _settings_view(conn, user.id, request.app.state.settings)


@router.put("/me/settings")
def put_settings(
    user: UserDep, conn: DbDep, body: SettingsBody, request: Request
) -> dict[str, Any]:
    conn.execute(
        """
        insert into public.notification_settings
            (user_id, digest_hour, timezone, push_enabled, email_enabled, paused)
        values (%s, %s, %s, %s, %s, %s)
        on conflict (user_id) do update set digest_hour = excluded.digest_hour,
            timezone = excluded.timezone, push_enabled = excluded.push_enabled,
            email_enabled = excluded.email_enabled, paused = excluded.paused
        """,
        (user.id, body.digest_hour, body.timezone, body.push_enabled, body.email_enabled,
         body.paused),
    )  # fmt: skip
    conn.commit()
    return _settings_view(conn, user.id, request.app.state.settings)


# ---- push ----------------------------------------------------------------------------------


@router.get("/push/public-key")
def push_key(conn: DbDep) -> dict[str, str]:
    return {"key": public_key(signing_key(conn))}


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class Subscription(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: PushKeys
    device: str | None = Field(default=None, max_length=120)

    @field_validator("endpoint")
    @classmethod
    def known_push_service(cls, v: str) -> str:
        if not allowed_endpoint(v):
            raise ValueError("Not a browser push address")
        return v


class Unsubscribe(BaseModel):
    endpoint: str = Field(max_length=1000)


@router.post("/me/push/subscribe", status_code=status.HTTP_201_CREATED)
def subscribe(user: UserDep, conn: DbDep, body: Subscription) -> dict[str, bool]:
    conn.execute(
        """
        insert into public.push_subscriptions (user_id, endpoint, p256dh, auth, device)
        values (%s, %s, %s, %s, %s)
        on conflict (endpoint) do update set user_id = excluded.user_id,
            p256dh = excluded.p256dh, auth = excluded.auth, device = excluded.device
        """,
        (user.id, body.endpoint, body.keys.p256dh, body.keys.auth, body.device),
    )
    conn.commit()
    return {"subscribed": True}


@router.post("/me/push/unsubscribe")
def unsubscribe(user: UserDep, conn: DbDep, body: Unsubscribe) -> dict[str, bool]:
    conn.execute(
        "delete from public.push_subscriptions where user_id = %s and endpoint = %s",
        (user.id, body.endpoint),
    )
    conn.commit()
    return {"subscribed": False}


@router.post("/me/push/test")
def test_push(user: UserDep, conn: DbDep, request: Request) -> dict[str, int]:
    """Test T4.6: sends a test notification to every device you turned on."""
    url = request.app.state.settings.app_url
    message = {"title": "Career agent", "body": "Notifications work.", "url": f"{url}/today"}
    with request.app.state.http_client() as client:
        counts = push_to_user(conn, client, user.id, message, url)
    if not any(counts.values()):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Turn on notifications on this phone first."
        )
    return counts


# ---- invites and sign-up -----------------------------------------------------------------


class SignupBody(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=72)
    invite_code: str = Field(min_length=6, max_length=16)

    @field_validator("email")
    @classmethod
    def looks_like_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address")
        return v


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(conn: DbDep, body: SignupBody, request: Request) -> dict[str, bool]:
    with request.app.state.http_client() as client:
        try:
            accounts.sign_up(
                conn, client, request.app.state.settings, body.email, body.password,
                body.invite_code,
            )  # fmt: skip
        except accounts.SignupError as exc:
            conn.rollback()
            raise HTTPException(exc.status, exc.message) from exc
    return {"created": True}


class InviteBody(BaseModel):
    note: str | None = Field(default=None, max_length=80)


def _owner_only(conn, user_id) -> None:
    if not accounts.is_owner(conn, user_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the app owner can invite people.")


@router.get("/me/invites")
def invites(user: UserDep, conn: DbDep, request: Request) -> dict[str, Any]:
    _owner_only(conn, user.id)
    return {
        "invites": accounts.list_invites(conn, user.id),
        "users": accounts.user_count(conn),
        "max_users": request.app.state.settings.max_users,
        "signup_ready": bool(request.app.state.settings.supabase_secret_key),
    }


@router.post("/me/invites", status_code=status.HTTP_201_CREATED)
def new_invite(user: UserDep, conn: DbDep, body: InviteBody) -> dict[str, Any]:
    _owner_only(conn, user.id)
    try:
        row = accounts.create_invite(conn, user.id, (body.note or "").strip() or None)
    except accounts.SignupError as exc:
        raise HTTPException(exc.status, exc.message) from exc
    conn.commit()
    return row


@router.delete("/me/invites/{code}", status_code=status.HTTP_204_NO_CONTENT)
def remove_invite(user: UserDep, conn: DbDep, code: str) -> None:
    _owner_only(conn, user.id)
    if not accounts.delete_invite(conn, user.id, code):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unused invite not found.")
    conn.commit()
