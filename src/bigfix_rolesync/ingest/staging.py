"""DuckDB in-memory staging layer for BigFix-RoleSync.

Creates and populates three staging tables used across the data ingestion
pipeline.  A SINGLE ``duckdb.connect(':memory:')`` connection is created
by :func:`open_staging_db` and passed to :class:`StagingManager` and
:class:`~bigfix_rolesync.ingest.identity_matcher.IdentityMatcher`.

Design decisions (02-CONTEXT.md):
  D-14  DuckDB is in-memory — ``duckdb.connect(':memory:')``, fresh per run.
  D-15  Three staging tables: stg_bigfix_computers, stg_axonious_users,
        stg_unmatched — schemas defined verbatim.
  D-16  A single connection is created once in handle_run() and passed to ALL
        components.  Components MUST NOT call ``duckdb.connect()`` themselves
        (each call creates a separate, isolated in-memory database — Pitfall 1).
"""

from __future__ import annotations

import datetime
from contextlib import contextmanager
from typing import Generator

import duckdb


# ---------------------------------------------------------------------------
# DDL constants (D-15)
# ---------------------------------------------------------------------------

_DDL_STG_BIGFIX_COMPUTERS = """
CREATE TABLE stg_bigfix_computers (
    computer_id   VARCHAR,
    computer_name VARCHAR,  -- NULL: D-04 relevance returns no computer name
    user_name     VARCHAR,
    snapshot_date DATE
)
"""

_DDL_STG_AXONIOUS_USERS = """
CREATE TABLE stg_axonious_users (
    email      VARCHAR,
    firstName  VARCHAR,
    lastName   VARCHAR,
    title      VARCHAR,
    department VARCHAR,
    adGroups   VARCHAR,
    userId     VARCHAR,
    entraid    VARCHAR
)
"""

_DDL_STG_UNMATCHED = """
CREATE TABLE stg_unmatched (
    computer_id     VARCHAR,
    bigfix_username VARCHAR,
    reason          VARCHAR,
    snapshot_date   DATE
)
"""

# Three indexes for Phase 3 joins (D-15)
_DDL_INDEXES = [
    "CREATE INDEX idx_bf_username ON stg_bigfix_computers(user_name)",
    "CREATE INDEX idx_ax_userId ON stg_axonious_users(userId)",
    "CREATE INDEX idx_ax_email ON stg_axonious_users(email)",
]


# ---------------------------------------------------------------------------
# Context manager factory
# ---------------------------------------------------------------------------

@contextmanager
def open_staging_db() -> Generator[duckdb.DuckDBPyConnection, None, None]:
    """Context manager that yields a fresh in-memory DuckDB connection.

    The connection is the SOLE duckdb.connect(':memory:') call in this module.
    Pass it to :class:`StagingManager` and
    :class:`~bigfix_rolesync.ingest.identity_matcher.IdentityMatcher` so
    all components share a single database (D-16).

    No commit is needed for in-memory DuckDB — data is not persisted to disk.

    Yields:
        An open :class:`duckdb.DuckDBPyConnection`.

    Example::

        with open_staging_db() as conn:
            staging = StagingManager(conn)
            staging.create_tables()
    """
    conn = duckdb.connect(":memory:")
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# StagingManager
# ---------------------------------------------------------------------------

class StagingManager:
    """Owns the DuckDB staging layer.

    Accepts a shared DuckDB connection (D-16) and provides methods to create
    the three staging tables with indexes and bulk-load data from BigFix and
    Axonious sources via ``executemany`` (NFR-01 performance).

    Never calls ``duckdb.connect()`` — the connection is constructor-injected.

    Args:
        conn: A :class:`duckdb.DuckDBPyConnection` created by
              :func:`open_staging_db` or by the caller.  This is the ONE
              shared connection for the entire pipeline run (D-16).
    """

    def __init__(self, conn: duckdb.DuckDBPyConnection) -> None:
        # D-16: Store the shared connection.  NEVER call duckdb.connect() here.
        self._conn = conn

    def create_tables(self) -> None:
        """Create the three staging tables and three indexes.

        Executes each DDL statement in sequence.  No commit is needed for
        in-memory DuckDB.

        Tables created:
          - stg_bigfix_computers — BigFix endpoint inventory (D-15)
          - stg_axonious_users   — Axonious directory extract (D-15)
          - stg_unmatched        — Unresolvable BigFix usernames (D-15)

        Indexes created (for Phase 3 joins):
          - idx_bf_username  ON stg_bigfix_computers(user_name)
          - idx_ax_userId    ON stg_axonious_users(userId)
          - idx_ax_email     ON stg_axonious_users(email)
        """
        self._conn.execute(_DDL_STG_BIGFIX_COMPUTERS)
        self._conn.execute(_DDL_STG_AXONIOUS_USERS)
        self._conn.execute(_DDL_STG_UNMATCHED)

        for stmt in _DDL_INDEXES:
            self._conn.execute(stmt)

    def load_bigfix_computers(self, records: list[dict]) -> None:
        """Bulk-insert BigFix computer-user records into stg_bigfix_computers.

        Builds a list of 4-tuples from the input record dicts and uses
        ``executemany`` for efficient batch insertion (NFR-01).

        ``computer_name`` is expected to be ``None`` for records produced by
        the D-04 relevance expression (Pitfall 4 — relevance does not return
        computer names).

        Args:
            records: List of dicts with keys: computer_id, computer_name,
                     user_name, snapshot_date.
        """
        tuples = [
            (
                r["computer_id"],
                r.get("computer_name"),  # NULL: D-04 relevance returns no name
                r["user_name"],
                r["snapshot_date"],
            )
            for r in records
        ]
        self._conn.executemany(
            "INSERT INTO stg_bigfix_computers VALUES (?, ?, ?, ?)",
            tuples,
        )

    def load_axonious_users(self, rows: list[dict]) -> None:
        """Bulk-insert Axonious user rows into stg_axonious_users.

        Only the 8 columns defined in D-15 are stored; extra columns from the
        CSV (e.g. ``adGroups_list``) are silently dropped.

        ``adGroups`` is stored as the raw pipe-delimited string (D-17); the
        split list (``adGroups_list``) is a convenience key added by
        :class:`~bigfix_rolesync.ingest.axonious_parser.AxoniousParser` but
        not persisted to DuckDB.

        Args:
            rows: List of dicts from
                  :meth:`~bigfix_rolesync.ingest.axonious_parser.AxoniousParser.parse`.
                  Extra keys are ignored.
        """
        tuples = [
            (
                r.get("email"),
                r.get("firstName"),
                r.get("lastName"),
                r.get("title"),
                r.get("department"),
                r.get("adGroups"),   # raw pipe-delimited string (D-17)
                r.get("userId"),
                r.get("entraid"),
            )
            for r in rows
        ]
        self._conn.executemany(
            "INSERT INTO stg_axonious_users VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            tuples,
        )
