# Phase 2: Data Ingestion - Pattern Map

**Mapped:** 2026-06-13
**Files analyzed:** 13 new/modified files
**Analogs found:** 13 / 13

---

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `src/bigfix_rolesync/ingest/__init__.py` | module-init | — | `src/bigfix_rolesync/db/__init__.py` | exact |
| `src/bigfix_rolesync/ingest/bigfix_client.py` | service | request-response | `src/bigfix_rolesync/audit/audit_logger.py` | role-match |
| `src/bigfix_rolesync/ingest/axonious_parser.py` | service | file-I/O | `src/bigfix_rolesync/__main__.py` (export-audit CSV section) | role-match |
| `src/bigfix_rolesync/ingest/staging.py` | service | CRUD | `src/bigfix_rolesync/db/connection.py` + `db/schema.py` | role-match |
| `src/bigfix_rolesync/ingest/identity_matcher.py` | service | transform | `src/bigfix_rolesync/db/schema.py` (DDL + index pattern) | partial-match |
| `src/bigfix_rolesync/config/loader.py` (modify) | config | — | self | exact |
| `src/bigfix_rolesync/__main__.py` (modify) | entrypoint | request-response | self | exact |
| `pyproject.toml` (modify) | config | — | self | exact |
| `tests/test_bigfix_client.py` | test | request-response | `tests/test_main_handlers.py` | exact (mock pattern) |
| `tests/test_axonious_parser.py` | test | file-I/O | `tests/test_config_loader.py` | role-match |
| `tests/test_staging.py` | test | CRUD | `tests/test_connection_factory.py` | role-match |
| `tests/test_identity_matcher.py` | test | transform | `tests/test_audit_logger.py` | role-match |
| `tests/test_ingest_integration.py` | test | integration | `tests/test_main_handlers.py` | role-match |

---

## Pattern Assignments

### `src/bigfix_rolesync/ingest/__init__.py` (module-init)

**Analog:** `src/bigfix_rolesync/db/__init__.py`

**Module docstring + minimal body pattern** (lines 1-1):
```python
"""Database layer for BigFix-RoleSync."""
```

**Apply this structure:**
```python
"""Data ingestion layer for BigFix-RoleSync.

Provides BigFixClient, AxoniousParser, StagingManager, IdentityMatcher,
and the open_staging_db context manager factory.
"""

from bigfix_rolesync.ingest.bigfix_client import BigFixClient
from bigfix_rolesync.ingest.axonious_parser import AxoniousParser
from bigfix_rolesync.ingest.staging import StagingManager, open_staging_db
from bigfix_rolesync.ingest.identity_matcher import IdentityMatcher

__all__ = [
    "BigFixClient",
    "AxoniousParser",
    "StagingManager",
    "open_staging_db",
    "IdentityMatcher",
]
```

---

### `src/bigfix_rolesync/ingest/bigfix_client.py` (service, request-response)

**Analog:** `src/bigfix_rolesync/audit/audit_logger.py`

**Module docstring pattern** (audit_logger.py lines 1-14):
```python
"""Dual-write audit logger for BigFix-RoleSync.

Every role-change event is persisted to two destinations simultaneously:
  1. audit.log (file) ...
  2. audit_log (SQLite table) ...

Design decisions (CONTEXT.md):
  D-02  JSON format in both file and DB timestamp field
"""
```

**Imports pattern** (audit_logger.py lines 16-22):
```python
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bigfix_rolesync.db.connection import open_connection
```
Copy this style: `from __future__ import annotations` first, stdlib imports alphabetically, then project imports.

**Class constructor pattern** (audit_logger.py lines 26-42):
```python
class AuditLogger:
    """Writes role-change events to both the audit file and the SQLite table.

    Args:
        db_path: Path to the SQLite database file.
        log_dir: Directory where audit.log lives.  If None the file-write is
                 skipped (useful in tests that only test DB writes).
    """

    def __init__(
        self,
        db_path: str | Path,
        log_dir: str | Path | None = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._log_dir = Path(log_dir) if log_dir else None
        self._logger = logging.getLogger("bigfix_rolesync.audit")
```
Logger name convention: `logging.getLogger("bigfix_rolesync.ingest.bigfix")`.

**Logger usage pattern** (audit_logger.py lines 110-114):
```python
self._logger.error(
    "Failed to write to audit.log",
    extra={"ctx": {"error": str(exc), "path": str(log_path)}},
)
```
All `logger.warning()` / `logger.info()` calls must use `extra={"ctx": {...}}` for structured JSON output.

**Internal helper division pattern** (audit_logger.py lines 99-148):
```python
# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------

def _write_to_file(self, event: dict[str, Any]) -> None:
    """Append a JSON line to audit.log."""
    ...

def _write_to_db(self, ...) -> None:
    """Insert a row into audit_log.  Logs error and continues on failure."""
    ...
```
Use `# ------------------------------------------------------------------` section dividers for `# Public API` and `# Internal helpers`.

**Error handling in helpers** (audit_logger.py lines 143-147):
```python
    except Exception as exc:  # noqa: BLE001
        self._logger.error(
            "Failed to write audit_log to DB",
            extra={"ctx": {"error": str(exc), "user_name": user_name}},
        )
```
Bare-except is `Exception` with `# noqa: BLE001`. Never swallow errors silently — always log at ERROR.

---

### `src/bigfix_rolesync/ingest/axonious_parser.py` (service, file-I/O)

**Analog:** `src/bigfix_rolesync/__main__.py` (export-audit CSV section, lines 183-241)

**CSV read pattern from `__main__.py`** (lines 200-218):
```python
query = (
    "SELECT timestamp, user_name, computer_id ..."
)
...
with open_connection(db_path) as conn:
    rows = conn.execute(query, params).fetchall()

fieldnames = [...]
with open(output_file, "w", newline="", encoding="utf-8") as fh:
    writer = csv.DictWriter(fh, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(dict(row))
```
Note: `newline=""` on `open()` is required for `csv` module; always specify `encoding="utf-8"`. For Axonious CSV reading, use `encoding="utf-8-sig"` (RESEARCH.md Pattern 3) as the primary attempt.

**Module-level docstring with design decisions pattern** (loader.py lines 1-10):
```python
"""Configuration loader for BigFix-RoleSync.

...

Design decisions (from CONTEXT.md):
  D-04  Config at config/config.json relative to project root
  ...
"""
```
Reference the D-NN decision numbers in the docstring.

**Imports pattern:**
```python
from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Any

from bigfix_rolesync.logging.setup import LoggerFactory
```

**Constructor pattern** (follow audit_logger.py):
```python
class AxoniousParser:
    """Parses the daily Axonious CSV export into a list of dicts.

    Args:
        None — stateless; all parameters passed to parse().
    """

    def __init__(self) -> None:
        self._logger = LoggerFactory.get_logger("ingest.axonious")
```

**Path validation pattern** (config_validator.py lines 105-121):
```python
def check_csv_path(self) -> CheckResult:
    csv_path_str = self._config.get("axonious_csv_path", "")
    if not csv_path_str:
        return False, "Config field 'axonious_csv_path' is missing or empty"
    csv_path = Path(csv_path_str)
    if csv_path.exists():
        return True, f"CSV OK: {csv_path} exists"
    return False, f"CSV not found: {csv_path}"
```
For `AxoniousParser.parse()`, validate path exists before opening; raise `FileNotFoundError` if missing.

---

### `src/bigfix_rolesync/ingest/staging.py` (service, CRUD)

**Analog:** `src/bigfix_rolesync/db/connection.py` + `src/bigfix_rolesync/db/schema.py`

**Context manager factory pattern** (connection.py lines 67-93):
```python
@contextmanager
def open_connection(db_path: str | Path) -> Generator[sqlite3.Connection, None, None]:
    """Context manager that yields a configured connection and closes it on exit.

    Rolls back any uncommitted transaction if an exception occurs, then closes
    the connection.
    """
    conn = get_connection(db_path)
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
```
Copy this structure exactly for `open_staging_db()` — use `contextmanager` from `contextlib`, yield the DuckDB connection in `try`, close in `finally`. No rollback needed for DuckDB in-memory (there are no persistent commits).

**DDL constant pattern** (schema.py lines 28-92):
```python
_DDL_ROLE_DEFINITIONS = """
CREATE TABLE IF NOT EXISTS role_definitions (
    role_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    role_name    TEXT    NOT NULL UNIQUE,
    ...
);
"""

_DDL_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_results_user      ON results (user_name);",
    ...
]
```
Define DDL as module-level string constants (`_DDL_STG_BIGFIX_COMPUTERS`, `_DDL_STG_AXONIOUS_USERS`, `_DDL_STG_UNMATCHED`, `_DDL_INDEXES`). Keep SQL out of method bodies.

**Schema initialisation pattern** (schema.py lines 99-127):
```python
def initialize_db(db_path: str | Path) -> None:
    """Create all tables and indexes.  Safe to call on an existing database."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")

        conn.execute(_DDL_ROLE_DEFINITIONS)
        ...
        for stmt in _DDL_INDEXES:
            conn.execute(stmt)

        conn.commit()
```
`StagingManager.create_tables()` calls `self._conn.execute()` for each DDL constant, then each index in a loop — no `conn.commit()` needed for DuckDB in-memory.

**Imports pattern** (from connection.py lines 1-22):
```python
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator
```
For staging.py: replace `sqlite3` with `duckdb`, add `import datetime`.

---

### `src/bigfix_rolesync/ingest/identity_matcher.py` (service, transform)

**Analog:** `src/bigfix_rolesync/db/schema.py` (DDL/index layout) + `src/bigfix_rolesync/audit/audit_logger.py` (class + logger pattern)

**Class-with-logger pattern** (audit_logger.py lines 26-42):
```python
class IdentityMatcher:
    """Resolves BigFix usernames against Axonious using a three-strategy cascade.

    Strategies tried in priority order (D-09):
      1. userId direct match
      2. email prefix (strip @domain from email column)
      3. entraid prefix (strip @domain from entraid column)

    Matching is case-sensitive (D-10).  'Wagga' is never passed to this class (D-11).
    Unmatched pairs are inserted into stg_unmatched (D-12).
    """

    def __init__(self) -> None:
        self._logger = LoggerFactory.get_logger("ingest.identity")
```

**Bulk insert pattern** (audit_logger.py lines 128-147):
```python
with open_connection(self._db_path) as conn:
    conn.execute(
        """
        INSERT INTO audit_log
            (timestamp, user_name, computer_id, ...)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (ts, user_name, computer_id, ...),
    )
    conn.commit()
```
For `IdentityMatcher`, use `conn.executemany(...)` (not `conn.execute`) for bulk unmatched inserts. DuckDB uses `?` positional params same as sqlite3.

---

### `src/bigfix_rolesync/config/loader.py` (modify — add fields)

**Analog:** self (lines 40-58)

**`_REQUIRED_FIELDS` pattern** (loader.py lines 40-48):
```python
_REQUIRED_FIELDS: dict[str, type | tuple[type, ...]] = {
    "bigfix_api_url": str,
    "bigfix_api_token": str,
    "bigfix_timeout_sec": (int, float),
    "db_path": str,
    "log_level": str,
    "log_dir": str,
    "dry_run": bool,
}
```
Add two entries to this dict — copy the type annotation format exactly:
```python
    "axonious_csv_path": str,
    "ssl_verify": bool,
```

**`_ENV_OVERRIDES` pattern** (loader.py lines 56-59):
```python
_ENV_OVERRIDES: dict[str, str] = {
    "BIGFIX_TOKEN": "bigfix_api_token",
    "BIGFIX_DB_PATH": "db_path",
}
```
Optionally add `"BIGFIX_SSL_VERIFY"` override if desired (Claude's discretion per CONTEXT.md).

**`_SENSITIVE_FIELDS` pattern** (loader.py line 53):
```python
_SENSITIVE_FIELDS = {"bigfix_api_token"}
```
Do NOT add `axonious_csv_path` or `ssl_verify` here — they are not secrets. `bigfix_api_token` already covers all sensitive data.

---

### `src/bigfix_rolesync/__main__.py` (modify — handle_run)

**Analog:** self (lines 64-117)

**handle_run structure** (lines 64-117):
```python
def handle_run(args, config_path: Path | None = None) -> int:
    # 1. Load config
    try:
        loader = ConfigLoader()
        config = loader.load(config_path)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    # 2. Set up logging
    log_dir = config.get("log_dir", "logs")
    log_level = config.get("log_level", "INFO")
    factory = LoggerFactory(log_dir=log_dir, level=log_level)
    factory.configure()
    logger = LoggerFactory.get_logger("main")

    dry_run = getattr(args, "dry_run", False) or config.get("dry_run", False)

    # 3. Phase 2: DuckDB staging pipeline
    ...

    return 0
```

**DB error handling pattern** (lines 100-107):
```python
    try:
        db_path = config.get("db_path", "data/rolesync.db")
        initialize_db(db_path)
        logger.info("Database initialised", extra={"ctx": {"db_path": db_path}})
    except Exception as exc:  # noqa: BLE001
        logger.error("Database initialisation failed", extra={"ctx": {"error": str(exc)}})
        print(f"Database error: {exc}", file=sys.stderr)
        return 1
```
Follow the same try/except pattern for each pipeline stage: log at ERROR with `extra={"ctx": ...}`, print to stderr, return 1.

**New imports to add** at top of file (after existing imports):
```python
import duckdb

from bigfix_rolesync.ingest import (
    BigFixClient,
    AxoniousParser,
    StagingManager,
    open_staging_db,
    IdentityMatcher,
)
```

---

### `pyproject.toml` (modify — add dependencies)

**Analog:** self

Add to `[project.dependencies]`:
```toml
dependencies = [
    "requests>=2.32",
    "duckdb>=1.5",
]
```
Use `>=` lower-bound pinning — consistent with how Phase 1 already declares pytest/coverage in `[dependency-groups]`.

---

### `tests/test_bigfix_client.py` (test, request-response)

**Analog:** `tests/test_main_handlers.py`

**Test file header pattern** (test_main_handlers.py lines 1-22):
```python
"""Tests for the subcommand handlers in bigfix_rolesync.__main__."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from bigfix_rolesync.__main__ import (
    handle_export_audit,
    ...
)
```

**`patch` mock pattern** (test_main_handlers.py lines 91-97):
```python
def test_run_db_error_returns_1(
    self, temp_config_file: Path
) -> None:
    with patch(
        "bigfix_rolesync.__main__.initialize_db",
        side_effect=Exception("DB error"),
    ):
        args = _make_args()
        result = handle_run(args, config_path=temp_config_file)
    assert result == 1
```
For BigFixClient tests, patch `"bigfix_rolesync.ingest.bigfix_client.requests.Session"` — the full dotted path where the name is used, not where it is defined.

**Class-based test grouping pattern** (test_main_handlers.py lines 48-97):
```python
class TestHandleRun:
    def test_run_with_valid_config_returns_0(...) -> None: ...
    def test_run_dry_run_flag_returns_0(...) -> None: ...
    def test_run_missing_config_returns_2(...) -> None: ...
```
Group by subject class/function: `TestBigFixClientFetch`, `TestBigFixClientRetry`, `TestBigFixClientAuth`.

**`MagicMock` response pattern** (test_main_handlers.py lines 91-97 + RESEARCH.md Pattern 7):
```python
from unittest.mock import MagicMock, patch

def test_fetch_parses_tuples(self):
    with patch("bigfix_rolesync.ingest.bigfix_client.requests.Session") as MockSession:
        instance = MockSession.return_value
        instance.post.return_value.status_code = 200
        instance.post.return_value.text = SAMPLE_BESAPI_XML
        instance.post.return_value.raise_for_status.return_value = None

        client = BigFixClient("https://bf.example.com:52311/api", "user", "token")
        records = client.fetch()

        assert len(records) == 2
        assert all(r["user_name"] != "Wagga" for r in records)
```

---

### `tests/test_axonious_parser.py` (test, file-I/O)

**Analog:** `tests/test_config_loader.py`

**File-based test fixture pattern** (test_config_loader.py lines 50-56):
```python
def _make_config(self, tmp_path: Path, overrides: dict) -> Path:
    from tests.conftest import VALID_CONFIG
    cfg = VALID_CONFIG.copy()
    cfg.update(overrides)
    p = tmp_path / "config.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p
```
Adopt the same helper method for CSV creation:
```python
def _make_csv(self, tmp_path: Path, rows: list[str]) -> Path:
    header = "email,firstName,lastName,title,department,adGroups,userId,entraid\n"
    p = tmp_path / "axonious.csv"
    p.write_text(header + "\n".join(rows), encoding="utf-8")
    return p
```

**`pytest.raises` assertion pattern** (test_config_loader.py lines 58-66):
```python
def test_missing_single_field_collected(self, tmp_path: Path) -> None:
    ...
    with pytest.raises(ConfigError) as exc_info:
        loader.load(p)
    assert "missing" in str(exc_info.value).lower()
    err = exc_info.value
    assert len(err.errors) >= 1
```
Use for testing `AxoniousParser` validation errors (FileNotFoundError when CSV missing).

**`monkeypatch` / `caplog` for WARNING test:**
```python
def test_skip_missing_email_logs_warning(self, tmp_path: Path, caplog) -> None:
    csv_file = self._make_csv(tmp_path, [",,Smith,Engineer,IT,,u001,e001"])
    import logging
    with caplog.at_level(logging.WARNING, logger="bigfix_rolesync"):
        parser = AxoniousParser()
        rows = parser.parse(csv_file)
    assert len(rows) == 0
    assert any("email" in r.message.lower() for r in caplog.records)
```

**`conftest.py` fixture reuse** (conftest.py lines 72-81):
```python
@pytest.fixture
def temp_csv_file(temp_dir: Path) -> Path:
    """Create a minimal Axonious CSV file and return its path."""
    csv_path = temp_dir / "axonious.csv"
    csv_path.write_text(
        "email,firstName,lastName,title,department,adGroups,userId,entraid\n"
        "alice@example.com,Alice,Smith,Engineer,IT,\"GroupA;GroupB\",u001,e001\n",
        encoding="utf-8",
    )
    return csv_path
```
Reuse `temp_csv_file` fixture for happy-path tests. Use `tmp_path` + `_make_csv()` for edge cases.

---

### `tests/test_staging.py` (test, CRUD)

**Analog:** `tests/test_connection_factory.py`

**DB connection test pattern** (test_connection_factory.py lines 14-51):
```python
class TestGetConnection:
    def test_returns_sqlite_connection(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        conn = get_connection(db)
        assert isinstance(conn, sqlite3.Connection)
        conn.close()

    def test_wal_mode_enabled(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        conn = get_connection(db)
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        conn.close()
        assert mode == "wal"
```
Replace with DuckDB pattern:
```python
import duckdb

@pytest.fixture
def staging_conn():
    conn = duckdb.connect(":memory:")
    yield conn
    conn.close()

class TestStagingManagerCreateTables:
    def test_tables_created(self, staging_conn):
        mgr = StagingManager(staging_conn)
        mgr.create_tables()
        tables = staging_conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
        ).fetchall()
        table_names = {row[0] for row in tables}
        assert "stg_bigfix_computers" in table_names
        assert "stg_axonious_users" in table_names
        assert "stg_unmatched" in table_names
```

**Context manager test pattern** (test_connection_factory.py lines 82-100):
```python
class TestOpenConnection:
    def test_context_manager_closes_on_exit(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with open_connection(db) as conn:
            conn.execute("INSERT INTO role_definitions ...")
            conn.commit()
        verify = get_connection(db)
        row = verify.execute("SELECT role_name FROM role_definitions ...").fetchone()
        verify.close()
        assert row is not None
```
Apply same pattern to `open_staging_db()` context manager test.

---

### `tests/test_identity_matcher.py` (test, transform)

**Analog:** `tests/test_audit_logger.py` (class grouping, fixture injection)

**Fixture + assertion pattern** (test_audit_logger.py lines 18-25):
```python
class TestAuditLoggerFileWrite:
    def test_writes_to_audit_log_file(self, temp_db_path: Path, temp_log_dir: Path) -> None:
        logger = AuditLogger(db_path=temp_db_path, log_dir=temp_log_dir)
        logger.log_role_change("alice", "PC001", None, "ADMIN")
        log_file = temp_log_dir / "audit.log"
        assert log_file.exists()
        lines = [l for l in log_file.read_text(encoding="utf-8").splitlines() if l.strip()]
        assert len(lines) == 1
```
Apply same inject-fixture + call-method + assert pattern:
```python
@pytest.fixture
def populated_staging(staging_conn):
    """Create tables and load minimal fixture data."""
    mgr = StagingManager(staging_conn)
    mgr.create_tables()
    mgr.load_axonious_users([{
        "email": "jsmith@example.com", "firstName": "John", "lastName": "Smith",
        "title": "Engineer", "department": "IT", "adGroups": "GroupA",
        "userId": "jsmith", "entraid": "jsmith@corp.onmicrosoft.com",
    }])
    return staging_conn

class TestIdentityMatcherStrategies:
    def test_userid_match_succeeds(self, populated_staging) -> None:
        bf_rows = [{"computer_id": "11111", "user_name": "jsmith", "snapshot_date": date.today()}]
        IdentityMatcher().match(populated_staging, bf_rows, [...axonious_rows...])
        count = populated_staging.execute("SELECT COUNT(*) FROM stg_unmatched").fetchone()[0]
        assert count == 0
```

---

### `tests/test_ingest_integration.py` (test, integration)

**Analog:** `tests/test_main_handlers.py` (full pipeline + patch)

**Full pipeline test pattern** (test_main_handlers.py lines 49-55 + patch usage):
```python
class TestHandleRun:
    def test_run_with_valid_config_returns_0(
        self, temp_config_file: Path, temp_db_path: Path, temp_log_dir: Path,
        temp_config_dict: dict
    ) -> None:
        args = _make_args(dry_run=False)
        result = handle_run(args, config_path=temp_config_file)
        assert result == 0
```
Integration test uses real DuckDB + real CSV fixture + mocked HTTP:
```python
class TestIngestPipeline:
    def test_end_to_end_wagga_filtered(self, staging_conn, temp_csv_file):
        with patch("bigfix_rolesync.ingest.bigfix_client.requests.Session") as MockSession:
            instance = MockSession.return_value
            instance.post.return_value.status_code = 200
            instance.post.return_value.text = SAMPLE_BESAPI_XML
            instance.post.return_value.raise_for_status.return_value = None

            client = BigFixClient("https://bf.example.com:52311/api", "user", "token")
            bf_records = client.fetch()

        parser = AxoniousParser()
        ax_rows = parser.parse(temp_csv_file)

        staging = StagingManager(staging_conn)
        staging.create_tables()
        staging.load_bigfix_computers(bf_records)
        staging.load_axonious_users(ax_rows)

        IdentityMatcher().match(staging_conn, bf_records, ax_rows)

        wagga_count = staging_conn.execute(
            "SELECT COUNT(*) FROM stg_bigfix_computers WHERE user_name='Wagga'"
        ).fetchone()[0]
        assert wagga_count == 0
```

**`SAMPLE_BESAPI_XML` module-level constant pattern:** Define as module-level string constant (like `VALID_CONFIG` in conftest.py lines 20-29) for reuse across test classes.

---

## Shared Patterns

### Logger Acquisition
**Source:** `src/bigfix_rolesync/logging/setup.py` lines 176-188
**Apply to:** `bigfix_client.py`, `axonious_parser.py`, `staging.py`, `identity_matcher.py`
```python
from bigfix_rolesync.logging.setup import LoggerFactory

# In __init__(self):
self._logger = LoggerFactory.get_logger("ingest.bigfix")   # or axonious / staging / identity
```

### Structured Log Call
**Source:** `src/bigfix_rolesync/audit/audit_logger.py` lines 110-114 and `__main__.py` lines 93-95
**Apply to:** All ingest modules
```python
self._logger.warning(
    "BigFix API request failed, retrying",
    extra={"ctx": {"attempt": attempt + 1, "delay_sec": delay, "error": str(exc)}},
)

logger.info(
    "Pipeline starting",
    extra={"ctx": {"dry_run": dry_run, "started_at": start_ts}},
)
```

### Bare-Except Pattern
**Source:** `src/bigfix_rolesync/audit/audit_logger.py` line 143, `__main__.py` lines 104-107
**Apply to:** All error handling blocks in ingest modules
```python
    except Exception as exc:  # noqa: BLE001
        self._logger.error(
            "Descriptive message",
            extra={"ctx": {"error": str(exc)}},
        )
```

### Sensitive Field Redaction
**Source:** `src/bigfix_rolesync/config/loader.py` lines 53, 202-210
**Apply to:** `bigfix_client.py` (never log `api_token`), `__main__.py` (use `loader.safe_repr(config)` when logging config)
```python
_SENSITIVE_FIELDS = {"bigfix_api_token"}

def safe_repr(self, config: dict[str, Any]) -> dict[str, Any]:
    return {
        k: "***REDACTED***" if k in _SENSITIVE_FIELDS else v
        for k, v in config.items()
    }
```

### Context Manager for Resources
**Source:** `src/bigfix_rolesync/db/connection.py` lines 67-93
**Apply to:** `src/bigfix_rolesync/ingest/staging.py` `open_staging_db()`
```python
@contextmanager
def open_connection(db_path: str | Path) -> Generator[sqlite3.Connection, None, None]:
    conn = get_connection(db_path)
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
```

### Collect-All-Errors Validation
**Source:** `src/bigfix_rolesync/config/loader.py` lines 162-200
**Apply to:** `config/loader.py` (D-15 additions must follow same `errors: list[str]` accumulation pattern — do not raise immediately on first error)
```python
@staticmethod
def _validate(config: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    missing = [f for f in _REQUIRED_FIELDS if f not in config]
    if missing:
        errors.append(f"Missing required fields: {missing}")
    for field, expected_type in _REQUIRED_FIELDS.items():
        if field not in config:
            continue
        value = config[field]
        if not isinstance(value, expected_type):
            ...
            errors.append(f"Field '{field}' must be ...")
    return errors
```

### Test Fixture Pattern
**Source:** `tests/conftest.py` lines 32-81
**Apply to:** `tests/test_bigfix_client.py`, `tests/test_staging.py`, `tests/test_identity_matcher.py`, `tests/test_ingest_integration.py`

The `staging_conn` fixture (a DuckDB in-memory connection) should be added to `conftest.py` alongside existing fixtures:
```python
@pytest.fixture
def staging_conn():
    """Yield a fresh in-memory DuckDB connection, closed after test."""
    import duckdb
    conn = duckdb.connect(":memory:")
    yield conn
    conn.close()
```

---

## No Analog Found

All 13 files have usable analogs in the existing Phase 1 codebase. No files require falling back to RESEARCH.md patterns exclusively, though RESEARCH.md Patterns 1–7 provide confirmed implementation detail that supplements the analog patterns above.

---

## Metadata

**Analog search scope:** `src/bigfix_rolesync/`, `tests/`
**Files scanned:** 15 source files, 10 test files
**Pattern extraction date:** 2026-06-13
