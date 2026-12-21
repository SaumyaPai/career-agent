"""Apply every SQL file in supabase/migrations, in name order.

Used by tests and CI against a plain Postgres. Production uses the Supabase CLI
(`supabase db push`) on the same files.

Usage: DATABASE_URL=postgresql://... python -m scripts.apply_migrations
"""

import os
import sys
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("*.sql"))


def apply_all(database_url: str) -> list[str]:
    applied = []
    with psycopg.connect(database_url, autocommit=False) as conn:
        for path in migration_files():
            conn.execute(path.read_text(encoding="utf-8"))
            applied.append(path.name)
        conn.commit()
    return applied


if __name__ == "__main__":
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL is not set")
    for name in apply_all(url):
        print(f"applied {name}")
