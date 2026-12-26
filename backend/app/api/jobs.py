"""Jobs, tracker and watchlist endpoints (Phase 3)."""

import datetime as dt
import uuid
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from app import repo
from app.api.routes import DbDep, LlmDep, UserDep
from app.jobs import store
from app.jobs.linkedin import track_links
from app.jobs.model import Posting
from app.jobs.normalize import normalise
from app.jobs.pipeline import RefreshError, refresh
from app.jobs.scoring import ai_fit, rule_fit
from app.jobs.sources import BOARD_FETCHERS
from app.studio.schema import ResumeContent, content_from_profile

router = APIRouter(prefix="/me")
PAGE = 50
Status = Literal["saved", "applied", "referral", "interview", "offer", "rejected"]


def _not_found(what: str = "Job") -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found.")


def _active_tracks(conn: psycopg.Connection, user_id: uuid.UUID) -> list[dict]:
    return [t for t in repo.list_tracks(conn, user_id) if t["active"]]


def _profile_texts(conn: psycopg.Connection, user_id: uuid.UUID) -> tuple[str, str]:
    """(text to match skills against, anonymised summary for the AI)."""
    profile = repo.get_profile(conn, user_id) or {}
    raw_text, _ = repo.latest_resume_source(conn, user_id)
    skills = " ".join(profile.get("skills") or [])
    return f"{skills}\n{raw_text or ''}", profile.get("anonymised_summary") or ""


# ---- jobs ----------------------------------------------------------------------------


@router.post("/jobs/refresh")
def refresh_jobs(user: UserDep, conn: DbDep, ai: LlmDep, request: Request) -> dict[str, Any]:
    profile_text, summary = _profile_texts(conn, user.id)
    with request.app.state.http_client() as client:
        try:
            return refresh(
                conn,
                user.id,
                request.app.state.settings,
                ai,
                client,
                tracks=repo.list_tracks(conn, user.id),
                profile_text=profile_text,
                summary=summary,
            )
        except RefreshError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


def _city_rank(job: dict, tracks: dict[Any, dict]) -> int:
    cities = list((tracks.get(job["track_id"]) or {}).get("cities") or [])
    if job["city"] in cities:
        return cities.index(job["city"])
    return len(cities) + (0 if job["remote"] else 1)


@router.get("/jobs")
def list_jobs(
    user: UserDep,
    conn: DbDep,
    track_id: uuid.UUID | None = None,
    city: str | None = None,
    remote: bool | None = None,
    company: str | None = None,
    days: int | None = None,
    saas: bool = False,
    min_fit: int = 0,
    q: str | None = None,
    hidden: bool = False,
    page: int = 1,
) -> dict[str, Any]:
    """Each job once, with its best track; sorted by fit, then city preference (T3.5)."""
    rows = store.list_matches(
        conn,
        user.id,
        track_id=track_id,
        city=city,
        remote=remote,
        company=company,
        days=days,
        saas=saas,
        query=q,
        include_hidden=hidden,
    )
    best: dict[Any, dict] = {}
    for r in rows:
        if r["id"] not in best or r["fit"] > best[r["id"]]["fit"]:
            best[r["id"]] = r
    tracks = {t["id"]: t for t in repo.list_tracks(conn, user.id)}
    jobs = [j for j in best.values() if j["fit"] >= min_fit]
    newest = max((j["posted_at"] or j["first_seen"]).timestamp() for j in jobs) if jobs else 0
    jobs.sort(
        key=lambda j: (
            -j["fit"],
            _city_rank(j, tracks),
            newest - (j["posted_at"] or j["first_seen"]).timestamp(),
        )
    )
    for j in jobs:
        j["track_name"] = (tracks.get(j["track_id"]) or {}).get("name")
    start = (max(page, 1) - 1) * PAGE
    return {
        "jobs": jobs[start : start + PAGE],
        "total": len(jobs),
        "cities": sorted({r["city"] for r in rows if r["city"]}),
        "last_run": store.last_run(conn, user.id),
    }


@router.get("/jobs/linkedin-links")
def linkedin_links(user: UserDep, conn: DbDep) -> list[dict[str, Any]]:
    return [
        {"track_id": t["id"], "track_name": t["name"], "links": track_links(t)}
        for t in _active_tracks(conn, user.id)
    ]


def _job_detail(conn: psycopg.Connection, user_id: uuid.UUID, job_id: uuid.UUID) -> dict:
    job = store.job_text(conn, job_id)
    matches = store.job_matches_for(conn, user_id, job_id) if job else []
    if job is None or not matches:
        raise _not_found()
    job.pop("fingerprint", None)
    return {
        "job": job,
        "matches": matches,
        "application": store.application_for_job(conn, user_id, job_id),
    }


@router.get("/jobs/{job_id}")
def get_job(user: UserDep, conn: DbDep, job_id: uuid.UUID) -> dict[str, Any]:
    return _job_detail(conn, user.id, job_id)


class HideBody(BaseModel):
    hidden: bool = True


@router.post("/jobs/{job_id}/hide")
def hide(user: UserDep, conn: DbDep, job_id: uuid.UUID, body: HideBody) -> dict[str, bool]:
    if not store.hide_job(conn, user.id, job_id, body.hidden):
        raise _not_found()
    conn.commit()
    return {"hidden": body.hidden}


class ManualJob(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    company: str = Field(min_length=1, max_length=120)
    location: str | None = Field(default=None, max_length=200)
    url: str | None = Field(default=None, max_length=1000)
    description: str = Field(min_length=50, max_length=30000)

    @field_validator("url")
    @classmethod
    def http_only(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if not v:
            return None
        if not v.startswith(("http://", "https://")):
            raise ValueError("Paste the full link, starting with https://")
        return v


@router.post("/jobs/manual", status_code=status.HTTP_201_CREATED)
def add_manual_job(user: UserDep, conn: DbDep, ai: LlmDep, body: ManualJob) -> dict[str, Any]:
    """A job you found yourself (e.g. on LinkedIn): fit-checked against every active track
    (test T3.11). Job text is public, so only the anonymised summary goes with it."""
    tracks = _active_tracks(conn, user.id)
    if not tracks:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Add or turn on a job track first.")
    posting = Posting(
        source="manual",
        external_id=uuid.uuid4().hex[:12],
        title=body.title,
        company=body.company,
        location=body.location,
        description=body.description,
        url=body.url,
        posted_at=dt.datetime.now(dt.UTC),
    )
    job = normalise(posting)
    job_id, _ = store.upsert_jobs(conn, [job])[job.fingerprint]
    profile_text, summary = _profile_texts(conn, user.id)
    fits = [(rule_fit(job, t, profile_text), t) for t in tracks]
    for fit, t in fits:
        store.upsert_match(conn, user.id, job_id, t["id"], fit)
    conn.commit()
    best_fit, best_track = max(fits, key=lambda x: x[0].score)
    if (better := ai_fit(job, best_track, summary, ai)) is not None:
        store.set_ai_fit(conn, user.id, job_id, best_track["id"], better)
        conn.commit()
    return _job_detail(conn, user.id, job_id)


class TailorBody(BaseModel):
    base_version_id: uuid.UUID | None = None
    track_id: uuid.UUID | None = None


@router.post("/jobs/{job_id}/tailor", status_code=status.HTTP_201_CREATED)
def tailor(user: UserDep, conn: DbDep, job_id: uuid.UUID, body: TailorBody) -> dict[str, Any]:
    """A resume version for this job: a copy of your main resume with the job filled in
    (test T3.12)."""
    detail = _job_detail(conn, user.id, job_id)
    job = detail["job"]
    track_id = body.track_id or detail["matches"][0]["track_id"]
    base = None
    if body.base_version_id:
        base = repo.get_version(conn, user.id, body.base_version_id)
        if base is None:
            raise _not_found("Resume version")
    else:
        mains = [v for v in repo.list_versions(conn, user.id) if v["parent_id"] is None]
        if mains:  # the first main version you made is your main resume
            first = min(mains, key=lambda v: v["created_at"])
            base = repo.get_version(conn, user.id, first["id"])
    if base is not None:
        content = ResumeContent.model_validate(base["content"])
    else:
        profile = repo.get_profile(conn, user.id)
        if profile is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload your resume first.")
        raw_text, links = repo.latest_resume_source(conn, user.id)
        content = content_from_profile(profile, raw_text, links)
    if repo.count_versions(conn, user.id) >= 30:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "You can keep up to 30 versions. Delete an old one first."
        )
    version = repo.create_version(
        conn,
        user.id,
        {
            "name": f"{job['title']} · {job['company']}"[:80],
            "parent_id": base["id"] if base else None,
            "track_id": track_id,
            "job_title": job["title"][:120],
            "company": job["company"][:120],
            "job_description": (job["description"] or "")[:20000],
        },
        content.model_dump(),
    )
    if (application := detail["application"]) is not None:
        store.update_application(
            conn, user.id, application["id"], {"resume_version_id": version["id"]}
        )
    conn.commit()
    return version


# ---- watchlist -----------------------------------------------------------------------


class WatchCreate(BaseModel):
    company: str = Field(min_length=1, max_length=120)
    ats: Literal["greenhouse", "lever", "ashby"]
    slug: str = Field(pattern=r"^[A-Za-z0-9._-]{1,80}$")


class WatchUpdate(BaseModel):
    active: bool


@router.get("/watchlist")
def get_watchlist(user: UserDep, conn: DbDep) -> list[dict[str, Any]]:
    store.seed_watchlist(conn, user.id)
    conn.commit()
    return store.list_watchlist(conn, user.id)


@router.post("/watchlist", status_code=status.HTTP_201_CREATED)
def add_watch(user: UserDep, conn: DbDep, body: WatchCreate, request: Request) -> dict[str, Any]:
    """Checks the career page works before saving it."""
    with request.app.state.http_client() as client:
        try:
            jobs = BOARD_FETCHERS[body.ats](client, body.slug, body.company)
        except Exception as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Couldn't open {body.company}'s {body.ats.title()} page with '{body.slug}'. "
                "Check the name in their careers link.",
            ) from exc
    row = store.add_watch(conn, user.id, body.company.strip(), body.ats, body.slug)
    if row is None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{body.company} is already on your list.")
    conn.commit()
    return {**row, "open_jobs": len(jobs)}


@router.patch("/watchlist/{watch_id}")
def update_watch(
    user: UserDep, conn: DbDep, watch_id: uuid.UUID, body: WatchUpdate
) -> dict[str, Any]:
    row = store.update_watch(conn, user.id, watch_id, body.active)
    if row is None:
        raise _not_found("Company")
    conn.commit()
    return row


@router.delete("/watchlist/{watch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_watch(user: UserDep, conn: DbDep, watch_id: uuid.UUID) -> None:
    if not store.delete_watch(conn, user.id, watch_id):
        raise _not_found("Company")
    conn.commit()


# ---- tracker -------------------------------------------------------------------------


class ApplicationCreate(BaseModel):
    job_id: uuid.UUID
    track_id: uuid.UUID | None = None
    status: Status = "saved"
    notes: str | None = Field(default=None, max_length=4000)
    follow_up: dt.date | None = None


class ApplicationUpdate(BaseModel):
    status: Status | None = None
    track_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=4000)
    follow_up: dt.date | None = None
    resume_version_id: uuid.UUID | None = None


@router.get("/applications")
def list_applications(
    user: UserDep, conn: DbDep, track_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    return store.list_applications(conn, user.id, track_id)


@router.post("/applications", status_code=status.HTTP_201_CREATED)
def create_application(user: UserDep, conn: DbDep, body: ApplicationCreate) -> dict[str, Any]:
    matches = store.job_matches_for(conn, user.id, body.job_id)
    if not matches:
        raise _not_found()
    values = body.model_dump()
    values["track_id"] = values["track_id"] or matches[0]["track_id"]
    if repo.get_track(conn, user.id, values["track_id"]) is None:
        raise _not_found("Job track")
    if values["status"] == "applied":
        values["applied_at"] = dt.datetime.now(dt.UTC)
    row = store.create_application(conn, user.id, values)
    if row is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This job is already in your tracker.")
    conn.commit()
    return row


@router.patch("/applications/{app_id}")
def update_application(
    user: UserDep, conn: DbDep, app_id: uuid.UUID, body: ApplicationUpdate
) -> dict[str, Any]:
    values = body.model_dump(exclude_unset=True)
    if values.get("track_id") and repo.get_track(conn, user.id, values["track_id"]) is None:
        raise _not_found("Job track")
    if values.get("resume_version_id") and not repo.get_version(
        conn, user.id, values["resume_version_id"]
    ):
        raise _not_found("Resume version")
    row = store.update_application(conn, user.id, app_id, values)
    if row is None:
        raise _not_found("Tracker item")
    conn.commit()
    return row


@router.delete("/applications/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(user: UserDep, conn: DbDep, app_id: uuid.UUID) -> None:
    if not store.delete_application(conn, user.id, app_id):
        raise _not_found("Tracker item")
    conn.commit()
