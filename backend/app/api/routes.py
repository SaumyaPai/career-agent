"""API endpoints for Phase 1: resume upload, profile, and job tracks."""

import logging
import uuid
from collections.abc import Iterator
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from app import repo
from app.ai.llm import LLMRouter
from app.api.models import MAX_ACTIVE_TRACKS, TrackCreate, TrackUpdate
from app.auth import User, current_user
from app.diagnostics import database_hint
from app.profile.anonymise import build_anonymised_summary
from app.profile.extract import extract_profile
from app.profile.schema import Profile
from app.resume.parser import MAX_UPLOAD_BYTES, ResumeError, parse_resume
from app.tracks.custom import CustomTrackError, CustomTrackRequest, draft_custom_track
from app.tracks.presets import TrackFields, load_presets

router = APIRouter()
log = logging.getLogger(__name__)


def db(request: Request) -> Iterator[psycopg.Connection]:
    url = request.app.state.settings.database_url
    if not url:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database is not configured.")
    try:
        conn = repo.connect(url)
    except (psycopg.Error, ValueError) as exc:
        log.warning("database connection failed: %s", type(exc).__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, database_hint(exc)) from exc
    with conn:
        yield conn


def llm(request: Request) -> LLMRouter:
    return request.app.state.llm


UserDep = Annotated[User, Depends(current_user)]
DbDep = Annotated[psycopg.Connection, Depends(db)]
LlmDep = Annotated[LLMRouter, Depends(llm)]


def _too_many_tracks() -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        f"You can have up to {MAX_ACTIVE_TRACKS} active tracks. Pause one to add another.",
    )


# ---- presets (public) ---------------------------------------------------------------


@router.get("/tracks/presets")
def list_presets() -> list[dict[str, Any]]:
    return [p.model_dump() for p in load_presets().values()]


# ---- profile and resume -------------------------------------------------------------


@router.get("/me/profile")
def get_profile(user: UserDep, conn: DbDep) -> dict[str, Any]:
    return {
        "profile": repo.get_profile(conn, user.id),
        "resume": repo.latest_resume(conn, user.id),
    }


@router.post("/me/resume", status_code=status.HTTP_201_CREATED)
def upload_resume(
    user: UserDep, conn: DbDep, ai: LlmDep, file: Annotated[UploadFile, File()]
) -> dict[str, Any]:
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    try:
        parsed = parse_resume(data)
    except ResumeError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    profile, method = extract_profile(parsed, ai)
    summary = build_anonymised_summary(profile)
    resume = repo.add_resume(conn, user.id, parsed, file.filename or "resume")
    repo.save_profile(conn, user.id, profile, summary)
    conn.commit()
    return {
        "profile": repo.get_profile(conn, user.id),
        "resume": resume,
        "extraction": method,
    }


@router.put("/me/profile")
def update_profile(user: UserDep, conn: DbDep, profile: Profile) -> dict[str, Any]:
    if repo.get_profile(conn, user.id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload a resume first.")
    repo.save_profile(conn, user.id, profile, build_anonymised_summary(profile))
    conn.commit()
    return {"profile": repo.get_profile(conn, user.id)}


# ---- tracks -------------------------------------------------------------------------


@router.get("/me/tracks")
def list_tracks(user: UserDep, conn: DbDep) -> list[dict[str, Any]]:
    return repo.list_tracks(conn, user.id)


@router.post("/me/tracks", status_code=status.HTTP_201_CREATED)
def create_track(user: UserDep, conn: DbDep, body: TrackCreate) -> dict[str, Any]:
    if body.preset_slug is not None:
        preset = load_presets().get(body.preset_slug)
        if preset is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown preset.")
        fields = TrackFields.model_validate(preset.model_dump())
    else:
        fields = body.fields  # type: ignore[assignment]
    if body.active and repo.count_active_tracks(conn, user.id) >= MAX_ACTIVE_TRACKS:
        raise _too_many_tracks()
    values = fields.model_dump() | body.model_dump(exclude={"fields"})
    track = repo.create_track(conn, user.id, values)
    conn.commit()
    return track


@router.patch("/me/tracks/{track_id}")
def update_track(
    user: UserDep, conn: DbDep, track_id: uuid.UUID, body: TrackUpdate
) -> dict[str, Any]:
    values = body.model_dump(exclude_unset=True, exclude={"fields"})
    if body.fields is not None:
        values |= body.fields.model_dump()
    if values.get("active") and (
        repo.count_active_tracks(conn, user.id, exclude=track_id) >= MAX_ACTIVE_TRACKS
    ):
        raise _too_many_tracks()
    try:
        track = repo.update_track(conn, user.id, track_id, values)
    except psycopg.errors.CheckViolation as exc:
        conn.rollback()
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Those values don't fit together."
        ) from exc
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    conn.commit()
    return track


@router.delete("/me/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_track(user: UserDep, conn: DbDep, track_id: uuid.UUID) -> None:
    if not repo.delete_track(conn, user.id, track_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found.")
    conn.commit()


@router.post("/me/tracks/custom-draft")
def custom_track_draft(user: UserDep, ai: LlmDep, body: CustomTrackRequest) -> dict[str, Any]:
    try:
        return draft_custom_track(body, ai).model_dump()
    except CustomTrackError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
