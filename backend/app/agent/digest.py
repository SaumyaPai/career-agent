"""The morning digest: top new jobs per track and follow-ups due (test T4.4).
Reads and a post idea join it in Phases 5 and 6."""

from datetime import date
from html import escape
from typing import Any

JOBS_PER_TRACK = 5
MIN_FIT = 40  # weaker matches stay on the Jobs page, out of the digest


def _place(row: dict) -> str:
    city = row.get("city")
    where = city if city and city != "India" else row.get("location") or city or ""
    if row.get("remote"):
        return f"Remote · {where}" if where and "remote" not in where.lower() else "Remote"
    return where


def pick_jobs(tracks: list[dict], matches: list[dict]) -> list[dict]:
    """Best new jobs per active track, each job once (under its best track)."""
    seen: set[Any] = set()
    best_first = sorted(matches, key=lambda m: -m["fit"])
    out = []
    for track in tracks:
        jobs = []
        for m in best_first:
            if len(jobs) >= JOBS_PER_TRACK:
                break
            if m["track_id"] != track["id"] or m["fit"] < MIN_FIT or m["job_id"] in seen:
                continue
            seen.add(m["job_id"])
            jobs.append(
                {
                    "id": str(m["job_id"]),
                    "title": m["title"],
                    "company": m["company"],
                    "place": _place(m),
                    "fit": m["fit"],
                    "url": m.get("url"),
                    "reason": (m.get("reasons") or [None])[0],
                }
            )
        out.append({"track_id": str(track["id"]), "name": track["name"], "jobs": jobs})
    return out


def compose(day: date, tracks: list[dict], matches: list[dict], follow_ups: list[dict]) -> dict:
    by_track = pick_jobs(tracks, matches)
    total = sum(len(t["jobs"]) for t in by_track)
    due = [
        {
            "id": str(f["id"]),
            "job_id": str(f["job_id"]),
            "title": f["title"],
            "company": f["company"],
            "status": f["status"],
            "follow_up": f["follow_up"].isoformat(),
        }
        for f in follow_ups
    ]
    if total == 0 and not due:
        headline = "Nothing new today. Your tracks are up to date."
    else:
        parts = []
        if total:
            parts.append(f"{total} new job{'s' if total != 1 else ''}")
        if due:
            parts.append(f"{len(due)} follow-up{'s' if len(due) != 1 else ''} due")
        headline = " · ".join(parts)
    return {
        "date": day.isoformat(),
        "headline": headline,
        "tracks": by_track,
        "follow_ups": due,
        "new_jobs": total,
        "empty": total == 0 and not due,
    }


def push_message(content: dict, app_url: str) -> dict:
    """Short enough for a lock-screen notification."""
    tops = [j for t in content["tracks"] for j in t["jobs"]]
    tops.sort(key=lambda j: -j["fit"])
    if tops:
        best = tops[0]
        body = f"Top: {best['title']} at {best['company']} ({best['fit']})"
        if content["follow_ups"]:
            body += f" · {len(content['follow_ups'])} follow-up due"
    elif content["follow_ups"]:
        f = content["follow_ups"][0]
        body = f"Follow up with {f['company']} about {f['title']}"
    else:
        body = "No new matches today. Tap to see your jobs."
    return {"title": content["headline"], "body": body[:180], "url": f"{app_url}/today"}


def email_message(content: dict, app_url: str) -> dict:
    """Subject, plain text and simple HTML (one column, works in any mail app)."""
    lines = [content["headline"], ""]
    html = [
        '<div style="font-family:system-ui,sans-serif;max-width:560px;margin:auto;color:#111">',
        f'<h1 style="font-size:20px">{escape(content["headline"])}</h1>',
    ]
    for t in content["tracks"]:
        if not t["jobs"]:
            continue
        lines.append(t["name"])
        html.append(f'<h2 style="font-size:16px;margin-top:24px">{escape(t["name"])}</h2><ul>')
        for j in t["jobs"]:
            link = f"{app_url}/jobs?job={j['id']}"
            lines.append(f"- {j['title']} · {j['company']} · {j['place']} · fit {j['fit']}")
            reason = f"<br><small>{escape(j['reason'])}</small>" if j.get("reason") else ""
            html.append(
                f'<li style="margin-bottom:8px"><a href="{escape(link)}">{escape(j["title"])}</a>'
                f" · {escape(j['company'])} · {escape(j['place'])} · fit {j['fit']}{reason}</li>"
            )
        html.append("</ul>")
        lines.append("")
    if content["follow_ups"]:
        lines.append("Follow-ups due")
        html.append('<h2 style="font-size:16px;margin-top:24px">Follow-ups due</h2><ul>')
        for f in content["follow_ups"]:
            lines.append(f"- {f['title']} · {f['company']}")
            html.append(f"<li>{escape(f['title'])} · {escape(f['company'])}</li>")
        html.append("</ul>")
    lines += ["", f"Open the app: {app_url}/today"]
    html.append(
        f'<p style="margin-top:24px"><a href="{escape(app_url)}/today">Open Career agent</a></p>'
        '<p style="color:#666;font-size:12px">Change the time or turn off emails in Settings.</p>'
        "</div>"
    )
    return {
        "subject": f"Career agent · {content['headline']}",
        "text": "\n".join(lines),
        "html": "".join(html),
    }
