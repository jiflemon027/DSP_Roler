---
phase: 01-foundation
reviewed: 2026-06-11T00:00:00Z
depth: standard
files_reviewed: 21
files_reviewed_list:
  - src/bigfix_rolesync/__init__.py
  - src/bigfix_rolesync/__main__.py
  - src/bigfix_rolesync/cli/parser.py
  - src/bigfix_rolesync/config/loader.py
  - src/bigfix_rolesync/logging/setup.py
  - src/bigfix_rolesync/db/schema.py
  - src/bigfix_rolesync/db/connection.py
  - src/bigfix_rolesync/validators/config_validator.py
  - src/bigfix_rolesync/audit/audit_logger.py
  - tests/conftest.py
  - tests/test_config_loader.py
  - tests/test_logging_setup.py
  - tests/test_db_schema.py
  - tests/test_connection_factory.py
  - tests/test_cli_parser.py
  - tests/test_validators.py
  - tests/test_audit_logger.py
  - tests/test_main_handlers.py
  - pyproject.toml
  - requirements.txt
  - config/config.template.json
findings:
  critical: 2
  warning: 5
  info: 4
  total: 11
status: issues_found
---

# Phase 01: Code Review Report

**Reviewed:** 2026-06-11T00:00:00Z
**Depth:** standard
**Files Reviewed:** 21
**Status:** issues_found

## Summary

The foundation scaffold is well-structured: stdlib-only, clean separation of concerns, consistent error-collection pattern in `ConfigLoader`, proper WAL+FK pragma setup, and solid test coverage across all modules. The dual-write audit logger design is sensible.

Two critical issues require attention before Phase 2 work builds on this base. First, the `--since` filter in `handle_export_audit` injects a user-controlled string directly into an SQL query without any format validation, and the lexicographic comparison against mixed-format timestamps is unreliable. Second, `LoggerFactory._configured` is a mutable class-level flag with no thread safety, and its sharing across all instances means test pollution is a latent production risk as well.

Five warnings cover correctness gaps in config validation, a type-safety hole in the `bool` check, incomplete error reporting in validator, and the class-level state design in `LoggerFactory`.

---

## Critical Issues

### CR-01: `--since` filter — no input validation and fragile lexicographic timestamp comparison

**File:** `src/bigfix_rolesync/__main__.py:207-209`

**Issue:** The `--since` argument is a free-form string accepted from the CLI and injected directly into the SQL query as `AND timestamp >= ?`. No validation is performed to confirm it is a valid date or matches the stored timestamp format. The `audit_log.timestamp` column stores full ISO 8601 strings (e.g., `2026-01-01T00:00:00+00:00`). A `--since` value of `2026-01-01` compares lexicographically to a full ISO string — this works by accident when both sides share the same `YYYY-MM-DD` prefix, but breaks for any stored value that uses a different format (e.g., UTC Zulu suffix `2026-01-01T00:00:00Z` will sort correctly, but the operator supplying `2026-1-1` will silently return wrong results). More critically, there is no rejection of malformed input.

**Fix:**
```python
import re

SINCE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# In handle_export_audit, before building the query:
if since:
    if not SINCE_RE.match(since):
        print(f"Invalid --since value '{since}': expected YYYY-MM-DD", file=sys.stderr)
        return 2
    # Normalise to ISO prefix for safe lexicographic comparison
    query += " AND timestamp >= ?"
    params.append(since)
```

Additionally, ensure `AuditLogger._write_to_db` always stores timestamps with a consistent format (it currently does — `datetime.now(tz=timezone.utc).isoformat()` produces `+00:00`). Document this contract.

---

### CR-02: `LoggerFactory._configured` class-level flag — non-atomic, shared across all instances, causes test pollution that can reach production

**File:** `src/bigfix_rolesync/logging/setup.py:91,124,160,167`

**Issue:** `_configured` is a class variable (`_configured: bool = False`). Every `LoggerFactory` instance checks and mutates this single shared flag. `reconfigure()` sets it to `False` then immediately calls `configure()` — this two-step is not atomic. In a multi-threaded context (or even in tests where teardown is interrupted), a second thread calling `reconfigure()` between the flag reset and the handler attachment will race and attach duplicate handlers, causing every log record to be written multiple times.

In tests, if a test raises before calling `factory.reconfigure()`, the flag remains `True` and all subsequent `LoggerFactory` instances in the test session become no-ops (they silently skip `configure()`). This is already visible in `test_logging_setup.py:107-112` where `test_configure_creates_log_dir` calls `factory.reconfigure()` at the end but would leave state dirty on failure.

The deeper issue is that handler attachment accumulates on the global `bigfix_rolesync` logger object, which persists for the entire process lifetime. Calling `reconfigure()` removes handlers before re-adding, but there is no lock guarding this sequence.

**Fix:**
```python
import threading

class LoggerFactory:
    _configured: bool = False
    _lock: threading.Lock = threading.Lock()
    _root_logger_name: str = "bigfix_rolesync"

    def configure(self) -> None:
        with LoggerFactory._lock:
            if LoggerFactory._configured:
                return
            # ... existing setup ...
            LoggerFactory._configured = True

    def reconfigure(self) -> None:
        with LoggerFactory._lock:
            LoggerFactory._configured = False
            root_logger = logging.getLogger(self._root_logger_name)
            for handler in list(root_logger.handlers):
                handler.close()
                root_logger.removeHandler(handler)
        self.configure()
```

---

## Warnings

### WR-01: `ConfigLoader._validate` — `bool` subclasses `int` in Python, so `dry_run: 1` passes type check

**File:** `src/bigfix_rolesync/config/loader.py:173-184`

**Issue:** The type check `isinstance(value, expected_type)` is used for all required fields. For `dry_run`, `expected_type` is `bool`. However `isinstance(True, int)` is `True` in Python, but the reverse — `isinstance(1, bool)` — is `False`. This means the current check correctly rejects integers for `bool` fields. But it does NOT correctly reject JSON `true`/`false` parsed as Python `bool` that happen to also be integers (they are not — Python `bool` is a subclass of `int`, so `isinstance(True, int)` is `True`).

The real issue is the opposite direction: `_REQUIRED_FIELDS["bigfix_timeout_sec"]` is `(int, float)`. Since `bool` is a subclass of `int`, a config file containing `"bigfix_timeout_sec": true` will pass the type check (`isinstance(True, (int, float))` is `True`) and also pass the `> 0` check (`True > 0` is `True`). A boolean in a numeric field is silently accepted.

**Fix:**
```python
# In _validate, add a bool-guard for numeric fields:
for field, expected_type in _REQUIRED_FIELDS.items():
    if field not in config:
        continue
    value = config[field]
    # Reject bool masquerading as int/float
    if expected_type in ((int, float), int, float) and isinstance(value, bool):
        errors.append(f"Field '{field}' must be numeric, got bool")
        continue
    if not isinstance(value, expected_type):
        ...
```

---

### WR-02: `axonious_csv_path` is not validated by `ConfigLoader` but is required by `ConfigValidator.check_csv_path()`

**File:** `src/bigfix_rolesync/config/loader.py:40-48` and `src/bigfix_rolesync/validators/config_validator.py:114`

**Issue:** `axonious_csv_path` is not listed in `_REQUIRED_FIELDS`. A config file that omits this field will load and validate successfully from `ConfigLoader.load()`, but will then fail at runtime in `check_csv_path()` with a soft "missing or empty" error rather than a startup-time `ConfigError`. Any Phase 2+ code that reads `config["axonious_csv_path"]` directly will raise an unguarded `KeyError`.

**Fix:** Add `axonious_csv_path` to `_REQUIRED_FIELDS`:
```python
_REQUIRED_FIELDS: dict[str, type | tuple[type, ...]] = {
    ...
    "axonious_csv_path": str,   # add this
}
```
Or, if the field is intentionally optional, document that explicitly and guard all access with `.get()`.

---

### WR-03: `handle_reset_db` — count and delete are not atomic; printed counts may be wrong

**File:** `src/bigfix_rolesync/__main__.py:167-171`

**Issue:** The handler reads `SELECT COUNT(*)` from both tables, then issues `DELETE FROM results` and `DELETE FROM audit_log`. These happen inside a single `with open_connection(...)` block but SQLite in WAL mode does not automatically serialise these four statements into one atomic transaction. If another process/connection writes a row between the COUNT and the DELETE (possible in WAL mode, which allows concurrent readers), the printed message "Deleted N result row(s)" will be inaccurate (it will show the count from before the new rows were inserted). In a lightly-used system this is cosmetic, but it is a correctness defect in the reported output.

Additionally, if the first `DELETE FROM results` succeeds but `DELETE FROM audit_log` raises, the `open_connection` context manager will roll back (good), but the error message printed is generic and does not tell the operator which table partially cleared.

**Fix:** Issue counts after the deletes (using `changes()` or re-querying after commit), or use `WITH ... DELETE ... RETURNING` semantics:
```python
with open_connection(db_path) as conn:
    conn.execute("DELETE FROM results")
    results_count = conn.execute("SELECT changes()").fetchone()[0]
    conn.execute("DELETE FROM audit_log")
    audit_count = conn.execute("SELECT changes()").fetchone()[0]
    conn.commit()
```

---

### WR-04: `ConfigValidator.check_db()` — creates the parent directory as a side-effect during a read-only validation check

**File:** `src/bigfix_rolesync/validators/config_validator.py:89-95`

**Issue:** When the DB path does not exist and its parent also does not exist, `check_db()` calls `parent.mkdir(parents=True, exist_ok=True)` and reports success. This is a destructive side-effect in a function that is documented as "non-destructive (read-only)". The `validate` subcommand is expected to only check — not modify — the environment.

**Fix:** Remove the `mkdir` call from `check_db()`. Simply check whether the parent directory exists and is writable:
```python
else:
    parent = db_path.parent
    if not parent.exists():
        return False, f"DB parent directory does not exist: {parent}"
    try:
        with tempfile.NamedTemporaryFile(dir=parent, delete=True):
            pass
        return True, f"DB OK: {db_path} is creatable in {parent}"
    except OSError as exc:
        return False, f"DB path not writable: {exc}"
```

---

### WR-05: `AuditLogger` silently swallows DB write failures with no observable signal to callers

**File:** `src/bigfix_rolesync/audit/audit_logger.py:143-147`

**Issue:** `_write_to_db` catches all exceptions and only calls `self._logger.error(...)`. If the Python logging system has not been configured (e.g., in Phase 2 code that constructs `AuditLogger` before `LoggerFactory.configure()` is called), the error message is discarded by the root logger's default `WARNING` level and the caller receives no indication that the DB write silently failed. This means audit records can be lost with no observable failure path.

The design comment says "graceful degradation" — but that should mean the file write still succeeds, not that all failures are completely silent. At minimum the DB failure should increment a counter or raise a specific sentinel exception that callers can catch.

**Fix:** Add a return value or counter to `log_role_change` indicating how many destinations succeeded:
```python
def log_role_change(self, ...) -> int:
    """Returns number of successful write destinations (0, 1, or 2)."""
    written = 0
    self._write_to_file(event)  # returns bool
    ...
```
Or at minimum ensure the `self._logger.error` call is made to the root logger at `WARNING` so it is always visible regardless of configuration state.

---

## Info

### IN-01: `parser.py` hardcodes version string separately from `__init__.py`

**File:** `src/bigfix_rolesync/cli/parser.py:40`

**Issue:** `version="%(prog)s 1.0.0"` is hardcoded. `__init__.py` also defines `__version__ = "1.0.0"`. These will drift.

**Fix:**
```python
from bigfix_rolesync import __version__
parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
```

---

### IN-02: `LoggerFactory.get_logger()` used before `configure()` is called produces a no-op logger

**File:** `src/bigfix_rolesync/logging/setup.py:176-188`

**Issue:** `get_logger()` is a classmethod that returns a logger with no handlers if `configure()` has not been called. There is no guard or warning. In `handle_run`, `get_logger("main")` is called on line 86 immediately after `factory.configure()` which is correct, but future callers could easily get this order wrong.

**Fix:** Add a check in `get_logger`:
```python
@classmethod
def get_logger(cls, module_name: str) -> logging.Logger:
    if not cls._configured:
        import warnings
        warnings.warn(
            "LoggerFactory.get_logger() called before configure(). "
            "Log output may be discarded.",
            stacklevel=2,
        )
    ...
```

---

### IN-03: `config.template.json` contains `_comment` and `_env_overrides` keys that will be ignored but not flagged

**File:** `config/config.template.json:2-5`

**Issue:** The template file includes `_comment` and `_env_overrides` metadata keys. If an operator copies this file directly to `config.json` without removing them, `ConfigLoader.load()` will silently accept the file (since those keys are not in `_REQUIRED_FIELDS` and no unknown-key check is performed). This is benign but could cause confusion when operators see unexpected keys in debug output.

**Fix:** Either document that metadata keys are stripped, or strip `_`-prefixed keys in `_read_file`:
```python
data = {k: v for k, v in data.items() if not k.startswith("_")}
```

---

### IN-04: `test_logging_setup.py:154` — variable name shadows built-in

**File:** `tests/test_logging_setup.py:154`

**Issue:** The list comprehension `[l for l in log_file.read_text(...).splitlines() if l.strip()]` uses `l` as the loop variable, which shadows the built-in `l` (not a built-in, but `l` is a poor choice that is indistinguishable from `1` in many fonts). This is a readability defect; same pattern at line 23 in `test_audit_logger.py`.

**Fix:** Rename to `line`:
```python
lines = [line for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
```

---

_Reviewed: 2026-06-11T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
