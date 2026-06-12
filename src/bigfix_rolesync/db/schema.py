"""SQLite schema initialisation for BigFix-RoleSync.

Creates four tables and their associated indexes on first run, and is safe to
call on an existing database (idempotent via CREATE TABLE IF NOT EXISTS — D-07).

Tables:
  role_definitions  — role metadata
  role_rules        — per-role eligibility conditions (FK -> role_definitions)
  results           — current user-role-computer assignments
  audit_log         — immutable change history

Design decisions (CONTEXT.md):
  D-07  Raw DDL, CREATE TABLE IF NOT EXISTS, no migration framework
  D-08  DB path from config, default data/rolesync.db
  D-09  PRAGMA journal_mode=WAL immediately after every sqlite3.connect()
"""

from __future__ import annotations

import sqlite3
from pathlib import Path


# ---------------------------------------------------------------------------
# DDL statements
# ---------------------------------------------------------------------------

_DDL_ROLE_DEFINITIONS = """
CREATE TABLE IF NOT EXISTS role_definitions (
    role_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    role_name    TEXT    NOT NULL UNIQUE,
    description  TEXT,
    priority     INTEGER NOT NULL DEFAULT 0,
    active_flag  INTEGER NOT NULL DEFAULT 1 CHECK (active_flag IN (0, 1)),
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_by   TEXT
);
"""

_DDL_ROLE_RULES = """
CREATE TABLE IF NOT EXISTS role_rules (
    rule_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    role_id          INTEGER NOT NULL REFERENCES role_definitions(role_id)
                             ON DELETE CASCADE,
    condition_type   TEXT    NOT NULL,
    condition_value  TEXT    NOT NULL,
    operator         TEXT    NOT NULL DEFAULT 'eq',
    priority         INTEGER NOT NULL DEFAULT 0,
    active_flag      INTEGER NOT NULL DEFAULT 1 CHECK (active_flag IN (0, 1))
);
"""

_DDL_RESULTS = """
CREATE TABLE IF NOT EXISTS results (
    user_name     TEXT NOT NULL,
    computer_id   TEXT NOT NULL,
    assigned_role TEXT NOT NULL,
    first_seen    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    last_seen     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    change_type   TEXT NOT NULL DEFAULT 'NEW',
    audit_ts      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (user_name, computer_id)
);
"""

_DDL_AUDIT_LOG = """
CREATE TABLE IF NOT EXISTS audit_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    user_name     TEXT    NOT NULL,
    computer_id   TEXT    NOT NULL,
    old_role      TEXT,
    new_role      TEXT,
    source_attrs  TEXT,
    task_id       TEXT,
    status        TEXT    NOT NULL DEFAULT 'SUCCESS',
    details       TEXT
);
"""

# Indexes for query performance
_DDL_INDEXES = [
    # results
    "CREATE INDEX IF NOT EXISTS idx_results_user      ON results (user_name);",
    "CREATE INDEX IF NOT EXISTS idx_results_computer  ON results (computer_id);",
    "CREATE INDEX IF NOT EXISTS idx_results_role      ON results (assigned_role);",
    # audit_log
    "CREATE INDEX IF NOT EXISTS idx_audit_timestamp   ON audit_log (timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_audit_user        ON audit_log (user_name);",
    # role_rules
    "CREATE INDEX IF NOT EXISTS idx_rules_role_id     ON role_rules (role_id);",
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def initialize_db(db_path: str | Path) -> None:
    """Create all tables and indexes.  Safe to call on an existing database.

    Args:
        db_path: Filesystem path to the SQLite database file.  The parent
                 directory is created if it does not exist.

    Raises:
        sqlite3.Error: On any database-level error.
    """
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(str(db_path)) as conn:
        # D-09: WAL mode immediately after connect
        conn.execute("PRAGMA journal_mode=WAL")
        # Enable FK constraints so role_rules.role_id is enforced
        conn.execute("PRAGMA foreign_keys=ON")

        conn.execute(_DDL_ROLE_DEFINITIONS)
        conn.execute(_DDL_ROLE_RULES)
        conn.execute(_DDL_RESULTS)
        conn.execute(_DDL_AUDIT_LOG)

        for stmt in _DDL_INDEXES:
            conn.execute(stmt)

        conn.commit()
