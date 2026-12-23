"""Shared fixtures."""

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

DATABASE_URL = os.environ.get("DATABASE_URL")
SHIM = Path(__file__).parent / "sql" / "supabase_shim.sql"


@pytest.fixture
def empty_db() -> Iterator[str]:
    """A brand-new database with the Supabase shim applied, dropped after the test."""
    if not DATABASE_URL:
        pytest.skip("DATABASE_URL not set")
    name = f"t_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
        admin.execute(f'create database "{name}"')
    params = conninfo_to_dict(DATABASE_URL)
    params["dbname"] = name
    url = make_conninfo(**params)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(SHIM.read_text())
    try:
        yield url
    finally:
        with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
            admin.execute(f'drop database if exists "{name}" with (force)')


@pytest.fixture
def migrated_db(empty_db: str) -> str:
    """An empty database with every migration applied."""
    from scripts.apply_migrations import apply_all

    apply_all(empty_db)
    return empty_db


@pytest.fixture
def users(migrated_db: str) -> tuple[uuid.UUID, uuid.UUID]:
    a, b = uuid.uuid4(), uuid.uuid4()
    with psycopg.connect(migrated_db, autocommit=True) as conn:
        conn.execute(
            "insert into auth.users (id, email) "
            "values (%s, 'a@example.com'), (%s, 'b@example.com')",
            (a, b),
        )
    return a, b
