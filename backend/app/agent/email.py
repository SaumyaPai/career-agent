"""Email digest through Brevo's free plan (300 a day). Optional: without a key, no email."""

import logging

import httpx2 as httpx

log = logging.getLogger(__name__)
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def email_available(settings) -> bool:
    return bool(settings.brevo_api_key and settings.digest_from_email)


def send_email(client: httpx.Client, settings, to: str, message: dict) -> bool:
    if not email_available(settings) or not to:
        return False
    try:
        r = client.post(
            BREVO_URL,
            headers={"api-key": settings.brevo_api_key, "accept": "application/json"},
            json={
                "sender": {"name": "Career agent", "email": settings.digest_from_email},
                "to": [{"email": to}],
                "subject": message["subject"],
                "htmlContent": message["html"],
                "textContent": message["text"],
            },
            timeout=20,
        )
    except httpx.HTTPError as exc:
        log.warning("email failed: %s", type(exc).__name__)
        return False
    if not r.is_success:
        log.warning("Brevo answered %s", r.status_code)
    return r.is_success
