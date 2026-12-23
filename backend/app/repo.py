"""Database reads and writes. Every query is scoped to one user's id."""

import uuid
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.profile.schema import Profile
from app.resume.parser import ParsedResume

TRACK_COLUMNS = (
    "id, preset_slug, name, title_synonyms, keywords, fit_rubric, learning_topics, "
    "post_pillars, interview_topics, cities, remote_ok, industries, min_years, max_years, "
    "priority, active, created_at, updated_at"
)
TRACK_WRITABLE = {
    "preset_slug",
    "name",
    "title_synonyms",
    "keywords",
    "fit_rubric",
    "learning_topics",
    "post_pillars",
    "interview_topics",
    "cities",
    "remote_ok",
    "industries",
    "min_years",
    "max_years",
    "priority",
    "active",
}


def connect(database_url: str, connect_timeout: int = 15) -> psycopg.Connection:
    # prepare_threshold=None: Supabase's poolers don't support server-side prepared statements.
    return psycopg.connect(
        database_url,
        row_factory=dict_row,
        prepare_threshold=None,
        connect_timeout=connect_timeout,
    )


def get_profile(conn: psycopg.Connection, user_id: uuid.UUID) -> dict[str, Any] | None:
    return conn.execute(
        "select full_name, headline, years_experience, skills, experience, projects, "
        "education, certifications, anonymised_summary, updated_at "
        "from public.profiles where user_id = %s",
        (user_id,),
    ).fetchone()


def save_profile(
    conn: psycopg.Connection, user_id: uuid.UUID, profile: Profile, summary: str
) -> None:
    d = profile.model_dump()
    conn.execute(
        """
        insert into public.profiles (user_id, full_name, headline, years_experience, skills,
            experience, projects, education, certifications, anonymised_summary)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        on conflict (user_id) do update set
            full_name = excluded.full_name, headline = excluded.headline,
            years_experience = excluded.years_experience, skills = excluded.skills,
            experience = excluded.experience, projects = excluded.projects,
            education = excluded.education, certifications = excluded.certifications,
            anonymised_summary = excluded.anonymised_summary
        """,
        (
            user_id,
            d["full_name"],
            d["headline"],
            d["years_experience"],
            d["skills"],
            Jsonb(d["experience"]),
            Jsonb(d["projects"]),
            Jsonb(d["education"]),
            d["certifications"],
            summary,
        ),
    )


def add_resume(
    conn: psycopg.Connection, user_id: uuid.UUID, parsed: ParsedResume, filename: str
) -> dict[str, Any]:
    return conn.execute(
        """
        insert into public.resumes (user_id, version, source_filename, source_type, raw_text,
            sections, layout)
        values (%s, coalesce((select max(version) from public.resumes where user_id = %s), 0) + 1,
            %s, %s, %s, %s, %s)
        returning version, source_filename, source_type, layout, created_at
        """,
        (
            user_id,
            user_id,
            filename[:200],
            parsed.source_type,
            parsed.raw_text,
            Jsonb(parsed.sections),
            Jsonb(parsed.layout),
        ),
    ).fetchone()


def latest_resume(conn: psycopg.Connection, user_id: uuid.UUID) -> dict[str, Any] | None:
    return conn.execute(
        "select version, source_filename, source_type, layout, created_at from public.resumes "
        "where user_id = %s order by version desc limit 1",
        (user_id,),
    ).fetchone()


def list_tracks(conn: psycopg.Connection, user_id: uuid.UUID) -> list[dict[str, Any]]:
    return conn.execute(
        f"select {TRACK_COLUMNS} from public.tracks where user_id = %s "
        "order by active desc, priority, created_at",
        (user_id,),
    ).fetchall()


def count_active_tracks(
    conn: psycopg.Connection, user_id: uuid.UUID, exclude: uuid.UUID | None = None
) -> int:
    row = conn.execute(
        "select count(*) as n from public.tracks where user_id = %s and active "
        "and id is distinct from %s",
        (user_id, exclude),
    ).fetchone()
    return int(row["n"])


def create_track(
    conn: psycopg.Connection, user_id: uuid.UUID, values: dict[str, Any]
) -> dict[str, Any]:
    cols = [c for c in values if c in TRACK_WRITABLE]
    placeholders = ", ".join(["%s"] * (len(cols) + 1))
    return conn.execute(
        f"insert into public.tracks (user_id, {', '.join(cols)}) values ({placeholders}) "
        f"returning {TRACK_COLUMNS}",
        (user_id, *[values[c] for c in cols]),
    ).fetchone()


def update_track(
    conn: psycopg.Connection, user_id: uuid.UUID, track_id: uuid.UUID, values: dict[str, Any]
) -> dict[str, Any] | None:
    cols = [c for c in values if c in TRACK_WRITABLE]
    if not cols:
        return conn.execute(
            f"select {TRACK_COLUMNS} from public.tracks where id = %s and user_id = %s",
            (track_id, user_id),
        ).fetchone()
    assignments = ", ".join(f"{c} = %s" for c in cols)
    return conn.execute(
        f"update public.tracks set {assignments} where id = %s and user_id = %s "
        f"returning {TRACK_COLUMNS}",
        (*[values[c] for c in cols], track_id, user_id),
    ).fetchone()


def delete_track(conn: psycopg.Connection, user_id: uuid.UUID, track_id: uuid.UUID) -> bool:
    cur = conn.execute(
        "delete from public.tracks where id = %s and user_id = %s", (track_id, user_id)
    )
    return cur.rowcount == 1


def latest_resume_text(conn: psycopg.Connection, user_id: uuid.UUID) -> str | None:
    row = conn.execute(
        "select raw_text from public.resumes where user_id = %s order by version desc limit 1",
        (user_id,),
    ).fetchone()
    return row["raw_text"] if row else None
