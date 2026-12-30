"""T1.6 / T2.8 / T3 (DB part): row-level security lets a signed-in user see only their own rows."""

import json
import uuid

import psycopg
import pytest

pytestmark = pytest.mark.db

ALICE, BOB = uuid.uuid4(), uuid.uuid4()
PHASE3 = ["job_matches", "applications", "watchlist", "job_runs", "job_settings"]
PHASE4 = ["notification_settings", "push_subscriptions", "digests"]


def _seed(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        for uid in (ALICE, BOB):
            conn.execute("insert into auth.users (id) values (%s)", (uid,))
            conn.execute(
                "insert into public.profiles (user_id, full_name) values (%s, %s)",
                (uid, f"user {uid}"),
            )
            conn.execute(
                "insert into public.tracks (user_id, name, title_synonyms, keywords)"
                " values (%s, 'AI PM', '{AI Product Manager}', '{PRD}')",
                (uid,),
            )
            conn.execute(
                "insert into public.resumes (user_id, version, source_filename, source_type,"
                " raw_text) values (%s, 1, 'cv.pdf', 'pdf', 'text')",
                (uid,),
            )
            conn.execute(
                "insert into public.resume_versions (user_id, name) values (%s, 'Main')", (uid,)
            )
            job = conn.execute(
                "insert into public.jobs (fingerprint, title, company) values (%s, 'PM', 'Acme')"
                " returning id",
                (f"fp-{uid}",),
            ).fetchone()[0]
            track = conn.execute(
                "select id from public.tracks where user_id = %s", (uid,)
            ).fetchone()[0]
            conn.execute(
                "insert into public.job_matches (user_id, job_id, track_id, rule_score)"
                " values (%s, %s, %s, 50)",
                (uid, job, track),
            )
            conn.execute(
                "insert into public.applications (user_id, job_id) values (%s, %s)", (uid, job)
            )
            conn.execute(
                "insert into public.watchlist (user_id, company, ats, slug)"
                " values (%s, 'Acme', 'lever', 'acme')",
                (uid,),
            )
            conn.execute("insert into public.job_runs (user_id) values (%s)", (uid,))
            conn.execute("insert into public.job_settings (user_id) values (%s)", (uid,))
            conn.execute("insert into public.notification_settings (user_id) values (%s)", (uid,))
            conn.execute(
                "insert into public.push_subscriptions (user_id, endpoint, p256dh, auth)"
                " values (%s, %s, 'k', 'a')",
                (uid, f"https://push.example.com/{uid}"),
            )
            conn.execute(
                "insert into public.digests (user_id, digest_date, content)"
                " values (%s, '2026-12-30', '{}')",
                (uid,),
            )
            conn.execute(
                "insert into public.invites (code, created_by) values (%s, %s)",
                ("INV" + uid.hex[:6].upper(), uid),
            )


def _as(conn: psycopg.Connection, role: str, sub: uuid.UUID | None) -> None:
    conn.execute(f"set role {role}")
    claims = json.dumps({"sub": str(sub)}) if sub else ""
    conn.execute("select set_config('request.jwt.claims', %s, false)", (claims,))


@pytest.mark.parametrize(
    "table", ["profiles", "tracks", "resumes", "resume_versions", *PHASE3, *PHASE4]
)
def test_user_sees_only_own_rows(migrated_db: str, table: str) -> None:
    _seed(migrated_db)
    with psycopg.connect(migrated_db) as conn:
        _as(conn, "authenticated", ALICE)
        rows = conn.execute(f"select user_id from public.{table}").fetchall()
    assert rows == [(ALICE,)]


@pytest.mark.parametrize(
    "table", ["profiles", "tracks", "resumes", "resume_versions", *PHASE3, *PHASE4]
)
def test_anonymous_sees_nothing(migrated_db: str, table: str) -> None:
    _seed(migrated_db)
    with psycopg.connect(migrated_db) as conn:
        _as(conn, "anon", None)
        assert conn.execute(f"select count(*) from public.{table}").fetchone() == (0,)


def test_user_cannot_write_rows_for_someone_else(migrated_db: str) -> None:
    _seed(migrated_db)
    with psycopg.connect(migrated_db) as conn:
        _as(conn, "authenticated", ALICE)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "insert into public.tracks (user_id, name, title_synonyms, keywords)"
                " values (%s, 'x', '{x}', '{x}')",
                (BOB,),
            )


def test_user_cannot_update_someone_elses_profile(migrated_db: str) -> None:
    _seed(migrated_db)
    with psycopg.connect(migrated_db) as conn:
        _as(conn, "authenticated", ALICE)
        cur = conn.execute(
            "update public.profiles set full_name = 'hacked' where user_id = %s", (BOB,)
        )
        assert cur.rowcount == 0


def test_fourth_active_track_is_rejected_by_database(migrated_db: str) -> None:
    """T1.9 backstop: the database refuses a 4th active track."""
    _seed(migrated_db)  # Alice already has 1 active track
    with psycopg.connect(migrated_db, autocommit=True) as conn:
        for i in range(2):
            conn.execute(
                "insert into public.tracks (user_id, name, title_synonyms, keywords)"
                " values (%s, %s, '{x}', '{x}')",
                (ALICE, f"track {i}"),
            )
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "insert into public.tracks (user_id, name, title_synonyms, keywords)"
                " values (%s, 'fourth', '{x}', '{x}')",
                (ALICE,),
            )
        # An inactive 4th track is fine.
        conn.execute(
            "insert into public.tracks (user_id, name, title_synonyms, keywords, active)"
            " values (%s, 'paused', '{x}', '{x}', false)",
            (ALICE,),
        )


def test_jobs_are_shared_read_only(migrated_db: str) -> None:
    _seed(migrated_db)
    with psycopg.connect(migrated_db) as conn:
        _as(conn, "authenticated", ALICE)
        assert conn.execute("select count(*) from public.jobs").fetchone() == (2,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "insert into public.jobs (fingerprint, title, company) values ('x', 'x', 'x')"
            )
    with psycopg.connect(migrated_db) as conn:
        _as(conn, "anon", None)
        assert conn.execute("select count(*) from public.jobs").fetchone() == (0,)


def test_invites_are_private_to_their_creator(migrated_db: str) -> None:
    _seed(migrated_db)
    with psycopg.connect(migrated_db) as conn:
        _as(conn, "authenticated", ALICE)
        rows = conn.execute("select created_by from public.invites").fetchall()
    assert rows == [(ALICE,)]


@pytest.mark.parametrize("table", ["app_secrets", "source_usage", "agent_runs"])
def test_server_only_tables_are_closed(migrated_db: str, table: str) -> None:
    with psycopg.connect(migrated_db, autocommit=True) as conn:
        conn.execute("insert into public.app_secrets (key, value) values ('k', 'secret')")
        for role, sub in (("authenticated", ALICE), ("anon", None)):
            _as(conn, role, sub)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(f"select * from public.{table}")
            conn.execute("reset role")
