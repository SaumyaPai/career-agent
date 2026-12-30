"""Web push to phones (iPhone home-screen app from iOS 16.4, Android, desktop browsers).

The signing key (VAPID) is made once by the server and kept in app_secrets, so there is
nothing to set up. Messages are encrypted for each device (RFC 8291) and posted to the
browser's push service; a 404 or 410 means the device turned notifications off.
"""

import base64
import json
import logging
import time
import uuid
from urllib.parse import urlparse

import http_ece
import httpx2 as httpx
import psycopg
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from py_vapid import Vapid02

log = logging.getLogger(__name__)
SECRET_KEY = "vapid_private_pem"
# Push services of Apple, Google, Mozilla and Microsoft; the server posts to nothing else.
PUSH_HOSTS = (
    "web.push.apple.com",
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    ".notify.windows.com",
)


def allowed_endpoint(endpoint: str) -> bool:
    url = urlparse(endpoint)
    host = (url.hostname or "").lower()
    ok_host = any(host == h or (h.startswith(".") and host.endswith(h)) for h in PUSH_HOSTS)
    return url.scheme == "https" and ok_host


def _b64d(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def signing_key(conn: psycopg.Connection) -> Vapid02:
    row = conn.execute(
        "select value from public.app_secrets where key = %s", (SECRET_KEY,)
    ).fetchone()
    if row is None:
        fresh = Vapid02()
        fresh.generate_keys()
        conn.execute(
            "insert into public.app_secrets (key, value) values (%s, %s) "
            "on conflict (key) do nothing",
            (SECRET_KEY, fresh.private_pem().decode()),
        )
        conn.commit()
        row = conn.execute(
            "select value from public.app_secrets where key = %s", (SECRET_KEY,)
        ).fetchone()
    return Vapid02.from_pem(row["value"].encode())


def public_key(vapid: Vapid02) -> str:
    """The 'application server key' the browser needs to subscribe."""
    raw = vapid.public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return _b64e(raw)


def encrypt(payload: bytes, p256dh: str, auth: str) -> bytes:
    return http_ece.encrypt(
        payload,
        private_key=ec.generate_private_key(ec.SECP256R1()),
        dh=_b64d(p256dh),
        auth_secret=_b64d(auth),
        version="aes128gcm",
    )


def send_one(client: httpx.Client, vapid: Vapid02, sub: dict, message: dict, contact: str) -> str:
    """'sent', 'gone' (device unsubscribed) or 'failed'."""
    endpoint = sub["endpoint"]
    if not allowed_endpoint(endpoint):
        return "gone"
    url = urlparse(endpoint)
    claims = {
        "aud": f"{url.scheme}://{url.netloc}",
        "sub": contact,
        "exp": int(time.time()) + 12 * 3600,
    }
    headers = dict(vapid.sign(claims))
    headers.update(
        {
            "TTL": "86400",
            "Urgency": "normal",
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
        }
    )
    try:
        body = encrypt(json.dumps(message).encode(), sub["p256dh"], sub["auth"])
        r = client.post(endpoint, content=body, headers=headers, timeout=15)
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("push failed: %s", type(exc).__name__)
        return "failed"
    if r.status_code in (404, 410):
        return "gone"
    if r.is_success:
        return "sent"
    log.warning("push service answered %s", r.status_code)
    return "failed"


def push_to_user(
    conn: psycopg.Connection,
    client: httpx.Client,
    user_id: uuid.UUID,
    message: dict,
    contact: str,
) -> dict[str, int]:
    subs = conn.execute(
        "select id, endpoint, p256dh, auth from public.push_subscriptions where user_id = %s",
        (user_id,),
    ).fetchall()
    counts = {"sent": 0, "gone": 0, "failed": 0}
    if not subs:
        return counts
    vapid = signing_key(conn)
    for sub in subs:
        result = send_one(client, vapid, sub, message, contact)
        counts[result] += 1
        if result == "gone":
            conn.execute("delete from public.push_subscriptions where id = %s", (sub["id"],))
        elif result == "sent":
            conn.execute(
                "update public.push_subscriptions set last_sent_at = now() where id = %s",
                (sub["id"],),
            )
    conn.commit()
    return counts
