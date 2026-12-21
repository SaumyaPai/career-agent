"""T0.3: migrations apply to an empty database, and re-running them is a no-op."""

import os
import uuid
from collections.abc import Iterator

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from scripts.apply_migrations import apply_all, migration_files

pytestmark = pytest.mark.db

DATABASE_URL = os.environ.get("DATABASE_URL")


@pytest.fixture
def empty_db() -> Iterator[str]:
    """A brand-new database, dropped after the test."""
    if not DATABASE_URL:
        pytest.skip("DATABASE_URL not set")
    name = f"t_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
        admin.execute(f'create database "{name}"')
    params = conninfo_to_dict(DATABASE_URL)
    params["dbname"] = name
    try:
        yield make_conninfo(**params)
    finally:
        with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
            admin.execute(f'drop database if exists "{name}" with (force)')


def test_migration_names_are_ordered_and_timestamped() -> None:
    names = [p.name for p in migration_files()]
    assert names, "no migration files found"
    assert names == sorted(names)
    for name in names:
        prefix = name.split("_", 1)[0]
        assert len(prefix) == 14 and prefix.isdigit(), f"{name} needs a 14-digit timestamp"


def test_migrations_apply_to_empty_database(empty_db: str) -> None:
    applied = apply_all(empty_db)
    assert applied == [p.name for p in migration_files()]
    with psycopg.connect(empty_db) as conn:
        assert conn.execute("select 1 from pg_extension where extname = 'vector'").fetchone()
        version = conn.execute(
            "select value from public.app_meta where key = 'schema_version'"
        ).fetchone()
        assert version is not None
        rls = conn.execute(
            "select relrowsecurity from pg_class where oid = 'public.app_meta'::regclass"
        ).fetchone()
        assert rls == (True,)


def test_rerunning_migrations_is_a_no_op(empty_db: str) -> None:
    apply_all(empty_db)
    with psycopg.connect(empty_db) as conn:
        before = conn.execute(
            "select table_name from information_schema.tables "
            "where table_schema = 'public' order by 1"
        ).fetchall()
        rows_before = conn.execute("select count(*) from public.app_meta").fetchone()
    apply_all(empty_db)  # must not raise
    with psycopg.connect(empty_db) as conn:
        after = conn.execute(
            "select table_name from information_schema.tables "
            "where table_schema = 'public' order by 1"
        ).fetchall()
        rows_after = conn.execute("select count(*) from public.app_meta").fetchone()
    assert before == after
    assert rows_before == rows_after
