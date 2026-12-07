"""PostgreSQL helpers: connection, error translation and the script runner.

The database lives in the numbered files in the ``database/`` folder.
``run_migrations`` applies files 01-05 (tables, indexes, views, triggers,
procedures). Every file is safe to run again, so this is called each time the
app starts: a missing table or procedure is created, existing data is kept.
"""
from __future__ import annotations

from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from agrilink.config import PROJECT_ROOT, database_url
from agrilink.errors import InsufficientStockError, RepositoryError

DATABASE_DIR = PROJECT_ROOT / "database"
STRUCTURE_SCRIPTS = ("01_schema.sql", "02_indexes.sql", "03_views.sql",
                     "04_triggers.sql", "05_stored_procedures.sql")


def connect(dsn: str | None = None, autocommit: bool = False) -> psycopg.Connection:
    """Open a connection whose rows are dictionaries."""
    return psycopg.connect(dsn or database_url(), row_factory=dict_row, autocommit=autocommit)


def translate_error(exc: psycopg.Error) -> Exception:
    """Turn a raw PostgreSQL error into a short message a user can understand."""
    code = getattr(exc, "sqlstate", None)
    message = (exc.diag.message_primary if exc.diag and exc.diag.message_primary else str(exc)).strip()
    if isinstance(exc, psycopg.OperationalError):
        return RepositoryError("Cannot reach PostgreSQL. Check that it is running and that .env is correct.")
    if code == "23503":
        return RepositoryError("This record is linked to other records (or the selected related record "
                               "does not exist), so the change was refused.")
    if code == "23505":
        return RepositoryError("That value already exists (for example the username is already taken).")
    if code == "23514":
        return RepositoryError(f"A database rule was broken ({exc.diag.constraint_name}).")
    if code == "P0001":                                   # RAISE EXCEPTION in a trigger / procedure
        if "stock" in message.lower() or "exceeds" in message.lower():
            return InsufficientStockError(message)
        return RepositoryError(message)
    return RepositoryError(f"Database error: {message}")


def run_script(path: Path, dsn: str | None = None) -> None:
    """Run one .sql file (autocommit, so the file's own BEGIN/COMMIT work)."""
    with connect(dsn, autocommit=True) as conn:
        conn.execute(path.read_text(encoding="utf-8"))


def run_migrations(dsn: str | None = None) -> list[str]:
    """Apply the structure scripts in order. Returns the file names applied."""
    applied = []
    for name in STRUCTURE_SCRIPTS:
        path = DATABASE_DIR / name
        if not path.exists():
            raise RepositoryError(f"Database script missing: {path}")
        try:
            run_script(path, dsn)
        except psycopg.Error as exc:
            raise RepositoryError(f"{name} failed: {translate_error(exc)}") from exc
        applied.append(name)
    return applied


def table_exists(conn: psycopg.Connection, table: str) -> bool:
    row = conn.execute("SELECT 1 FROM information_schema.tables "
                       "WHERE table_schema = 'public' AND table_name = %s", (table,)).fetchone()
    return row is not None
