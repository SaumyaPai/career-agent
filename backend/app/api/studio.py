"""Resume studio endpoints (Phase 2): versions, ATS score, rewrites, diff, export."""

import uuid
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field

from app import repo
from app.api.routes import DbDep, LlmDep, UserDep
from app.studio import ats
from app.studio.diff import diff
from app.studio.export import filename, to_docx, to_pdf
from app.studio.keywords import job_keywords
from app.studio.rewrite import RewriteError, RewriteRequest, rewrite_bullets
from app.studio.schema import ResumeContent, content_from_profile

router = APIRouter(prefix="/me/resume-versions")
MAX_VERSIONS = 30


class VersionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    source: Literal["profile", "blank", "copy"]
    copy_from: uuid.UUID | None = None
    track_id: uuid.UUID | None = None
    job_title: str | None = Field(default=None, max_length=120)
    company: str | None = Field(default=None, max_length=120)
    job_description: str | None = Field(default=None, max_length=20000)


class VersionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    track_id: uuid.UUID | None = None
    job_title: str | None = Field(default=None, max_length=120)
    company: str | None = Field(default=None, max_length=120)
    job_description: str | None = Field(default=None, max_length=20000)
    content: ResumeContent | None = None


class ScoreRequest(BaseModel):
    job_description: str | None = Field(default=None, max_length=20000)


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Resume version not found.")


def _load(conn: psycopg.Connection, user_id: uuid.UUID, version_id: uuid.UUID) -> dict:
    version = repo.get_version(conn, user_id, version_id)
    if version is None:
        raise _not_found()
    return version


def _check_track(conn: psycopg.Connection, user_id: uuid.UUID, track_id: uuid.UUID | None):
    if track_id is not None and repo.get_track(conn, user_id, track_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job track not found.")


def _keywords(
    conn: psycopg.Connection, user_id: uuid.UUID, version: dict, job_description: str | None
) -> tuple[list[str], str]:
    """Keywords to score against: a pasted job first, else the version's track, else the
    top active track."""
    track = repo.get_track(conn, user_id, version["track_id"]) if version["track_id"] else None
    if track is None:
        active = [t for t in repo.list_tracks(conn, user_id) if t["active"]]
        track = active[0] if active else None
    track_words = list(track["keywords"]) if track else []
    jd = (job_description or "").strip()
    if jd:
        words = job_keywords(jd, extra=track_words)
        if words:
            return words, "job"
    if track_words:
        return track_words, "track"
    return [], "none"


@router.get("")
def list_versions(user: UserDep, conn: DbDep) -> list[dict[str, Any]]:
    return repo.list_versions(conn, user.id)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_version(user: UserDep, conn: DbDep, body: VersionCreate) -> dict[str, Any]:
    if repo.count_versions(conn, user.id) >= MAX_VERSIONS:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"You can keep up to {MAX_VERSIONS} versions. Delete an old one first.",
        )
    _check_track(conn, user.id, body.track_id)
    values = body.model_dump(exclude={"source", "copy_from"})
    if body.source == "profile":
        profile = repo.get_profile(conn, user.id)
        if profile is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload your resume first.")
        raw_text, links = repo.latest_resume_source(conn, user.id)
        content = content_from_profile(profile, raw_text, links)
    elif body.source == "copy":
        if body.copy_from is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a version to copy.")
        parent = _load(conn, user.id, body.copy_from)
        content = ResumeContent.model_validate(parent["content"])
        values["parent_id"] = parent["id"]
        for k in ("track_id", "job_title", "company", "job_description"):
            if values.get(k) is None:
                values[k] = parent[k]
    else:
        content = ResumeContent()
    version = repo.create_version(conn, user.id, values, content.model_dump())
    conn.commit()
    return version


@router.get("/{version_id}")
def get_version(user: UserDep, conn: DbDep, version_id: uuid.UUID) -> dict[str, Any]:
    return _load(conn, user.id, version_id)


@router.put("/{version_id}")
def update_version(
    user: UserDep, conn: DbDep, version_id: uuid.UUID, body: VersionUpdate
) -> dict[str, Any]:
    values = body.model_dump(exclude_unset=True, exclude={"content"})
    if "track_id" in values:
        _check_track(conn, user.id, values["track_id"])
    content = body.content.model_dump() if body.content is not None else None
    version = repo.update_version(conn, user.id, version_id, values, content)
    if version is None:
        raise _not_found()
    conn.commit()
    return version


@router.delete("/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_version(user: UserDep, conn: DbDep, version_id: uuid.UUID) -> None:
    if not repo.delete_version(conn, user.id, version_id):
        raise _not_found()
    conn.commit()


@router.post("/{version_id}/score")
def score_version(
    user: UserDep, conn: DbDep, version_id: uuid.UUID, body: ScoreRequest | None = None
) -> dict[str, Any]:
    version = _load(conn, user.id, version_id)
    jd = body.job_description if body and body.job_description else version["job_description"]
    keywords, source = _keywords(conn, user.id, version, jd)
    latest = repo.latest_resume(conn, user.id)
    content = ResumeContent.model_validate(version["content"])
    return ats.score(content, keywords, source, latest["layout"] if latest else None)


@router.post("/{version_id}/rewrite")
def rewrite(
    user: UserDep, conn: DbDep, ai: LlmDep, version_id: uuid.UUID, body: RewriteRequest
) -> dict[str, Any]:
    version = _load(conn, user.id, version_id)
    keywords, _ = _keywords(conn, user.id, version, version["job_description"])
    try:
        return {"rewrites": rewrite_bullets(body, ai, keywords)}
    except RewriteError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.get("/{version_id}/diff")
def diff_version(user: UserDep, conn: DbDep, version_id: uuid.UUID) -> dict[str, Any]:
    version = _load(conn, user.id, version_id)
    parent = repo.get_version(conn, user.id, version["parent_id"]) if version["parent_id"] else None
    if parent is None:
        return {"against": None, "changes": []}
    changes = diff(
        ResumeContent.model_validate(parent["content"]),
        ResumeContent.model_validate(version["content"]),
    )
    return {"against": {"id": parent["id"], "name": parent["name"]}, "changes": changes}


@router.get("/{version_id}/export")
def export(
    user: UserDep, conn: DbDep, version_id: uuid.UUID, format: Literal["pdf", "docx"] = "pdf"
) -> Response:
    version = _load(conn, user.id, version_id)
    content = ResumeContent.model_validate(version["content"])
    if format == "pdf":
        data, media = to_pdf(content), "application/pdf"
    else:
        data = to_docx(content)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    name = filename(content, version["name"], format)
    return Response(
        data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
