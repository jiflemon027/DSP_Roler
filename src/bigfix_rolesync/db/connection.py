"""SQLite connection factory for BigFix-RoleSync.

Provides a single entry-point for obtaining database connections with the
mandatory PRAGMAs already applied (D-09: WAL, foreign keys enabled).

Every call to :func:`get_connection` sets:
  - ``PRAGMA journal_mode=WAL``   — enables non-blocking reads during writes
  - ``PRAGMA foreign_keys=ON``    — enforces FK constraints at runtime

The function supports use as a context manager so connections are
automatically closed when the ``with`` block exits.

Design decisions (CONTEXT.md):
  D-09  WAL mode immediately after sqlite3.connect()
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    """Open and configure a SQLite connection.

    Both WAL mode and foreign-key enforcement are set immediately after the
    connection is created (D-09).

    Args:
        db_path: Path to the SQLite database file.  The parent directory must
                 already exist (call :func:`~bigfix_rolesync.db.schema.initialize_db`
                 first to create it).

    Returns:
        An open ``sqlite3.Connection`` with ``detect_types`` enabled and
        ``row_factory`` set to :class:`sqlite3.Row` for convenient column
        access by name.

    Raises:
        sqlite3.OperationalError: If the database file cannot be opened.

    Example::

        conn = get_connection("data/rolesync.db")
        try:
            rows = conn.execute("SELECT * FROM results").fetchall()
        finally:
            conn.close()

        # Or use as context manager via open_connection():
        with open_connection("data/rolesync.db") as conn:
            rows = conn.execute("SELECT * FROM results").fetchall()
    """
    conn = sqlite3.connect(
        str(db_path),
        detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
    )
    # D-09: WAL mode immediately after connect
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def open_connection(db_path: str | Path) -> Generator[sqlite3.Connection, None, None]:
    """Context manager that yields a configured connection and closes it on exit.

    Rolls back any uncommitted transaction if an exception occurs, then closes
    the connection.

    Args:
        db_path: Path to the SQLite database file.

    Yields:
        An open, configured :class:`sqlite3.Connection`.

    Example::

        with open_connection("data/rolesync.db") as conn:
            conn.execute("INSERT INTO results ...")
            conn.commit()
    """
    conn = get_connection(db_path)
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
