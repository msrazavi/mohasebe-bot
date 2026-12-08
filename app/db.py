import os
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row


def connect():
    return psycopg.connect(
        os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=5, autocommit=True
    )


def one(db, sql: str, *args: Any):
    return db.execute(sql, args).fetchone()


def all_rows(db, sql: str, *args: Any):
    return db.execute(sql, args).fetchall()


def migrate(db, directory: Path = Path("migrations")):
    files = sorted(directory.glob("[0-9]*.sql"))
    if not files:
        raise RuntimeError("no migrations found")
    with db.transaction():
        one(db, "SELECT pg_advisory_xact_lock(913700)")
        db.execute("CREATE TABLE IF NOT EXISTS schema_versions (version text PRIMARY KEY)")
        for path in files:
            if not one(db, "SELECT version FROM schema_versions WHERE version=%s", path.name):
                db.execute(path.read_text(encoding="utf-8"))
                db.execute("INSERT INTO schema_versions(version) VALUES (%s)", (path.name,))
