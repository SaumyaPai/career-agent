"""Phase 4 rules, no database: digest (T4.4), schedule (T4.5), push encryption and
safety, email text."""

import re
from datetime import UTC, date, datetime
from pathlib import Path

import http_ece
import httpx2 as httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from py_vapid import Vapid02

from app.agent import digest as dg
from app.agent.daily import local_now
from app.agent.push import _b64e, allowed_endpoint, public_key, send_one

WORKFLOW = Path(__file__).parents[2] / ".github" / "workflows" / "daily-agent.yml"
DAY = date(2026, 12, 30)
PM, SDE = {"id": "t1", "name": "AI Product Manager"}, {"id": "t2", "name": "Software Engineer"}


def match(job: str, track: str, fit: int, **kw) -> dict:
    return {
        "job_id": job, "track_id": track, "fit": fit, "title": f"Role {job}",
        "company": "Northwind", "city": "Bangalore", "remote": False, "location": "Bengaluru",
        "url": f"https://example.com/{job}", "reasons": ["Entry-level role"], **kw,
    }  # fmt: skip


# ---- T4.4: the digest ------------------------------------------------------------------


def test_digest_with_jobs_and_follow_ups() -> None:
    matches = [match(f"p{i}", "t1", 90 - i) for i in range(8)]
    matches += [match("s1", "t2", 70), match("weak", "t2", 20)]
    matches.append(match("p0", "t2", 50))  # same job under a second track: shown once
    follow = [{"id": "a1", "job_id": "j9", "title": "APM", "company": "Contoso",
               "status": "applied", "follow_up": date(2026, 12, 29)}]  # fmt: skip
    d = dg.compose(DAY, [PM, SDE], matches, follow)
    pm, sde = d["tracks"]
    assert [j["id"] for j in pm["jobs"]] == ["p0", "p1", "p2", "p3", "p4"]  # top 5, best first
    assert [j["id"] for j in sde["jobs"]] == ["s1"]  # weak match left out, p0 not repeated
    assert d["new_jobs"] == 6 and not d["empty"]
    assert d["headline"] == "6 new jobs · 1 follow-up due"
    assert d["follow_ups"][0]["follow_up"] == "2026-12-29"

    push = dg.push_message(d, "https://app.example")
    assert push["title"] == d["headline"] and "Role p0 at Northwind (90)" in push["body"]
    assert push["url"] == "https://app.example/today"
    mail = dg.email_message(d, "https://app.example")
    assert "Role p0" in mail["text"] and "Software Engineer" in mail["html"]


def test_empty_digest_is_friendly() -> None:
    d = dg.compose(DAY, [PM], [match("w", "t1", 10)], [])
    assert d["empty"] and d["headline"] == "Nothing new today. Your tracks are up to date."
    assert "No new matches" in dg.push_message(d, "https://x")["body"]


def test_email_escapes_job_text() -> None:
    d = dg.compose(DAY, [PM], [match("x", "t1", 80, title="<script>x</script>")], [])
    assert "<script>" not in dg.email_message(d, "https://x")["html"]


# ---- T4.5: schedule ------------------------------------------------------------------------


def test_schedule_fires_on_the_hour_in_india() -> None:
    text = WORKFLOW.read_text()
    crons = re.findall(r'cron:\s*"([^"]+)"', text)
    assert crons == ["30 * * * *"]  # :30 UTC = :00 IST, every hour
    # The 01:30 UTC run is 07:00 in India, the default digest hour.
    seven = local_now(datetime(2026, 12, 30, 1, 30, tzinfo=UTC), "Asia/Kolkata")
    assert (seven.hour, seven.minute) == (7, 0)
    assert local_now(datetime(2026, 12, 30, 1, 30, tzinfo=UTC), "Not/AZone").hour == 7
    assert "X-Cron-Secret" in text and "secrets.CRON_SECRET" in text


# ---- push ----------------------------------------------------------------------------------


def test_only_real_push_services_are_allowed() -> None:
    assert allowed_endpoint("https://web.push.apple.com/QK7abc")
    assert allowed_endpoint("https://fcm.googleapis.com/fcm/send/abc")
    assert allowed_endpoint("https://db5p.notify.windows.com/w/?token=x")
    for bad in ("http://web.push.apple.com/x", "https://evil.com/web.push.apple.com",
                "https://web.push.apple.com.evil.com/x", "https://localhost:8000/x"):  # fmt: skip
        assert not allowed_endpoint(bad), bad


def test_push_is_encrypted_and_signed() -> None:
    browser = ec.generate_private_key(ec.SECP256R1())
    auth = b"0123456789abcdef"
    raw = browser.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    sub = {"endpoint": "https://web.push.apple.com/abc", "p256dh": _b64e(raw), "auth": _b64e(auth)}
    vapid = Vapid02()
    vapid.generate_keys()
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert send_one(client, vapid, sub, {"title": "Hi"}, "https://app.example") == "sent"
    req = seen[0]
    assert req.headers["Content-Encoding"] == "aes128gcm"
    assert req.headers["Authorization"].startswith("vapid t=")
    assert public_key(vapid) in req.headers["Authorization"]
    plain = http_ece.decrypt(req.content, private_key=browser, auth_secret=auth,
                             version="aes128gcm")  # fmt: skip
    assert plain == b'{"title": "Hi"}'

    gone = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(410)))
    assert send_one(gone, vapid, sub, {}, "https://app.example") == "gone"
    bad = {**sub, "endpoint": "https://evil.com/x"}
    assert send_one(client, vapid, bad, {}, "https://app.example") == "gone"
    assert len(seen) == 1  # nothing sent to an unknown host
