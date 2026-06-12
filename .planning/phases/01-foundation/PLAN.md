# Phase 1: Foundation - Detailed Implementation Plan

## Overview

**Phase Goal:** Build project scaffold, SQLite database schema, audit infrastructure, and CLI framework that enables Phases 2-5.

**Duration:** 1 week (~40-48 hours of development)

**Key Deliverables:**
- Python project structure with dependencies and virtual environment
- SQLite database with 4 tables (role_definitions, role_rules, results, audit_log)
- Audit logging infrastructure (file-based + SQLite)
- Configuration management with secret handling
- CLI framework with 4 subcommands (run, validate, reset-db, export-audit)
- Unit + integration tests with >90% coverage

---

## Requirements Mapping

This phase directly addresses:

- **FUN-02:** Role definition storage (SQLite `role_definitions` + `role_rules` tables)
- **FUN-06:** Audit logging infrastructure (file-based logs + SQLite `audit_log` table)
- **NFR-04:** Self-contained, operational (no external DB, no internet, Windows-native)
- **NFR-05:** Maintainability, tests (>90% coverage gate for Phase 1 code)

---

## Task Breakdown (12 Tasks)

### Wave 1: Foundation (Parallel) - ~20 hours

#### Task 1.1: Initialize Python Project Structure (4-5 hours)

**Objective:** Create project skeleton with directory layout and config template.

**Deliverables:**
- `pyproject.toml` with Python 3.11+ specification
- `setup.py` and `requirements.txt`
- Directory structure: `src/bigfix_rolesync/`, `tests/`, `config/`, `data/`, `logs/`
- `src/bigfix_rolesync/__init__.py` with `__version__ = "1.0.0"`
- `config/config.template.json` with all required fields
- `.gitignore` for Python projects
- `README.md` with quick start instructions

**Acceptance Criteria:**
- Directory structure complete with all `__init__.py` files
- `pyproject.toml` specifies Python 3.11+, project metadata, entry point
- Project builds: `pip install -e .` succeeds
- Template config has fields: bigfix_api_url, bigfix_timeout_sec, db_path, log_level, log_dir, dry_run
- `python -m bigfix_rolesync --help` shows CLI (placeholder for now)

**Implementation Reference per CONTEXT.md:**
- Use `argparse` (D-11: Claude's discretion on CLI library - stdlib preferred per project preference)
- No external dependencies (only stdlib)
- Config at `config/config.json` relative to install root per D-04
- Environment vars override config per D-05 (BIGFIX_TOKEN, BIGFIX_DB_PATH)

---

#### Task 1.2: Implement Configuration Loader (4-5 hours)

**Objective:** Build config.json parser with validation and environment variable override.

**Deliverables:**
- `src/bigfix_rolesync/config/loader.py` with `ConfigLoader` class
- Config validation: required fields, types, path existence
- Error collection - report ALL errors at once (D-06)
- Environment variable override logic

**Acceptance Criteria:**
- `ConfigLoader.load(path)` reads config.json and validates
- Missing fields reported in single error: "ConfigError: Missing: [field1, field2]"
- Type validation: catches invalid log levels, bad paths, non-numeric timeouts
- Environment override works: `os.getenv('BIGFIX_TOKEN') or config['bigfix_token']`
- Sensitive fields never printed to stdout/logs
- Test with 5 invalid configs (missing fields, bad types, bad paths)

**Implementation Reference:**
- Per D-05: Pattern is `os.getenv(ENV_VAR) or config_dict[key]`
- Per D-04: config file at `config/config.json` relative to project root
- Per D-06: Collect errors in list, validate(), report all at once

---

#### Task 1.3: Build Logging Infrastructure (4-5 hours)

**Objective:** Implement stdlib logging with custom JSON formatter and file rotation.

**Deliverables:**
- `src/bigfix_rolesync/logging/setup.py` with `LoggerFactory` class
- Custom `JSONFormatter` extending `logging.Formatter`
- 3 file handlers: execution.log, audit.log, error.log (each file separate)
- `TimedRotatingFileHandler` with midnight rotation, 30-day retention

**Acceptance Criteria:**
- JSON format per line: `{"ts": "2026-06-10T14:30:45.123", "level": "INFO", "module": "config", "msg": "...", "ctx": {...}}`
- ISO 8601 timestamps in UTC (D-02)
- `LoggerFactory.get_logger('module_name')` returns configured logger
- Rotation: daily at midnight, backups: `execution.log.2026-06-09`
- Each log file separated (not mixed)
- Write 100 lines, rotate handler, verify backup files exist

**Implementation Reference:**
- Per D-01: stdlib `logging` only, no external formatter libraries
- Per D-02: JSON-per-line format
- Per D-03: 3 files (execution.log, audit.log, error.log), midnight rotation, 30 backups

---

#### Task 1.4: Create SQLite Schema (5-6 hours)

**Objective:** Define and create 4 tables with indexes, constraints, WAL mode.

**Deliverables:**
- `src/bigfix_rolesync/db/schema.py` with `initialize_db()` function
- DDL for 4 tables:
  - `role_definitions` (role_id PK, role_name, description, priority, active_flag, created_at, updated_by)
  - `role_rules` (rule_id PK, role_id FK, condition_type, condition_value, operator, priority, active_flag)
  - `results` (user_name, computer_id, assigned_role, first_seen, last_seen, change_type, audit_ts)
  - `audit_log` (id PK, timestamp, user_name, computer_id, old_role, new_role, source_attrs, task_id, status, details)
- Indexes: results (user_name, computer_id, role), audit_log (timestamp, user_name)
- Foreign key constraints: role_rules.role_id → role_definitions.role_id

**Acceptance Criteria:**
- Database file created at configured path (default: `data/rolesync.db`)
- All 4 tables created with correct columns and types
- Indexes created for query performance (6 total)
- Foreign key constraints enforced
- Schema creation idempotent: calling `initialize_db()` twice succeeds
- Test: call twice, verify both succeed, schema identical
- WAL mode enabled per connection (D-09)

**Implementation Reference:**
- Per D-07: Raw DDL with `CREATE TABLE IF NOT EXISTS` for idempotency
- Per D-08: DB path from config, default `data/rolesync.db`
- Per D-09: `PRAGMA journal_mode=WAL` immediately after connection
- Use `sqlite3` stdlib, no ORMs

---

### Wave 2: CLI & Database Factory - ~12 hours

#### Task 1.5: Build CLI Argument Parser (4-5 hours)

**Objective:** Create argparse CLI with 4 subcommands.

**Deliverables:**
- `src/bigfix_rolesync/cli/parser.py` with `parse_args()` function
- Subcommands: `run`, `validate`, `reset-db`, `export-audit`
- `run` subcommand: `--dry-run` flag (D-10), optional `--config`
- `reset-db`: optional `--force` flag
- `export-audit`: `--since YYYY-MM-DD`, `--role ROLE_NAME`, `--output FILE` (optional)

**Acceptance Criteria:**
- All subcommands parse without errors
- Help text displays correctly: `python -m bigfix_rolesync --help`
- `--dry-run` flag present on run subcommand (D-10, D-11)
- `--config` allows custom config path
- Each subcommand has description
- Test: parse each subcommand, verify args captured

**Implementation Reference:**
- Per D-10, D-11: `--dry-run` blocks API dispatch only (DB writes still happen)
- Use `argparse`, no Click/Typer per project preference
- Subparsers for each command

---

#### Task 1.6: Implement Database Connection Factory (3-4 hours)

**Objective:** Create reusable SQLite connection factory with WAL mode.

**Deliverables:**
- `src/bigfix_rolesync/db/connection.py` with `get_connection(db_path)` function
- WAL mode enabled immediately after connection
- Foreign key constraints enabled
- Context manager support

**Acceptance Criteria:**
- `get_connection()` returns sqlite3.Connection
- WAL pragma applied: `conn.execute('PRAGMA journal_mode=WAL')` (D-09)
- Foreign keys enabled: `conn.execute('PRAGMA foreign_keys=ON')`
- Works with context manager: `with get_connection() as conn: ...`
- Test: open connection, verify WAL mode, insert/query/rollback

**Implementation Reference:**
- Per D-09: WAL mode immediately after `sqlite3.connect()`

---

#### Task 1.7: Implement Config Validation (3-4 hours)

**Objective:** Build `validate` subcommand that checks all infrastructure.

**Deliverables:**
- `src/bigfix_rolesync/validators/config_validator.py` with `ConfigValidator` class
- Methods: `check_config()`, `check_db()`, `check_csv_path()`, `check_bigfix_connectivity()`
- Combined `run_all_checks()` method

**Acceptance Criteria:**
- `validate` command checks:
  - Config file exists and parses ✓
  - Required fields present ✓
  - DB file writable (or creatable) ✓
  - CSV path exists ✓
  - BigFix API reachable ✓
- On failure: clear error message, exit code 1
- On success: "All checks passed", exit code 0
- Test with good and bad configs

**Implementation Reference:**
- Each check returns tuple (success: bool, message: str)

---

### Wave 3: Main Entrypoint & Audit - ~8 hours

#### Task 1.8: Create Main Entry Point (3-4 hours)

**Objective:** Wire CLI parser to subcommand handlers.

**Deliverables:**
- `src/bigfix_rolesync/__main__.py` with `main()` function
- Subcommand dispatcher routing to handlers
- Error handling and exit codes (0=success, 1=error, 2=config error)

**Acceptance Criteria:**
- `python -m bigfix_rolesync run` executes with "Pipeline starting..."
- `python -m bigfix_rolesync validate` calls validator
- `python -m bigfix_rolesync reset-db` prompts for confirmation
- `python -m bigfix_rolesync export-audit` reads audit table
- All subcommands log start/end with timestamps
- Exit codes correct

**Implementation Reference:**
- Handler functions in module: handle_run, handle_validate, handle_reset_db, handle_export_audit
- Use config loader and logger from Wave 1

---

#### Task 1.9: Implement Audit Log Writer (3-4 hours)

**Objective:** Create dual-write pattern: file + SQLite.

**Deliverables:**
- `src/bigfix_rolesync/audit/audit_logger.py` with `AuditLogger` class
- Methods: `log_role_change(user_name, computer_id, old_role, new_role, task_id, status)`
- File write to `audit.log` (JSON-per-line)
- DB write to `audit_log` table

**Acceptance Criteria:**
- Writes to both `audit.log` and `audit_log` table
- JSON format: `{"ts": "...", "user_name": "...", "computer_id": "...", "old_role": "...", "new_role": "...", "task_id": "...", "status": "..."}`
- Graceful degradation if DB write fails (log error, continue)
- Test: write 10 events, verify both file and DB have records

**Implementation Reference:**
- Per D-02: JSON format in both file and DB timestamp field
- Timestamp generated once, used for both writes

---

### Wave 4: CLI Commands - ~6 hours

#### Task 1.10: Implement Reset-DB Command (2-3 hours)

**Objective:** Implement `reset-db` subcommand.

**Deliverables:**
- `handle_reset_db()` function in main entry point
- Confirmation prompt logic
- Clear results and audit_log tables

**Acceptance Criteria:**
- Prompts: "Are you sure? This will delete all results and audit records. Type 'yes' to confirm:"
- `--force` flag skips confirmation
- On confirmation: `DELETE FROM results;` and `DELETE FROM audit_log;`
- Logs action with row counts deleted
- Exit code 0 on success, 1 on cancel or error

**Implementation Reference:**
- Use `input()` for prompt
- Count rows before delete to report

---

#### Task 1.11: Implement Export-Audit Command (3-4 hours)

**Objective:** Implement `export-audit` subcommand.

**Deliverables:**
- `handle_export_audit()` function
- CSV export logic with optional filters
- `--since YYYY-MM-DD`, `--role ROLE_NAME`, `--output FILE`

**Acceptance Criteria:**
- Default output to stdout
- `--output FILE` saves to file
- `--since YYYY-MM-DD` filters rows after date
- `--role ROLE_NAME` filters by role
- CSV headers: timestamp, user_name, computer_id, old_role, new_role, task_id, status
- Even with empty table in Phase 1, schema/headers correct
- Test: export empty table, export with test record

**Implementation Reference:**
- Use `csv.DictWriter` for formatting

---

### Wave 5: Testing - ~8 hours

#### Task 1.12: Write Unit & Integration Tests (6-8 hours)

**Objective:** Comprehensive test suite >90% coverage.

**Deliverables:**
- `tests/conftest.py` with pytest fixtures
- `tests/test_config_loader.py`
- `tests/test_logging_setup.py`
- `tests/test_db_schema.py`
- `tests/test_connection_factory.py`
- `tests/test_cli_parser.py`
- `tests/test_validators.py`
- `tests/test_audit_logger.py`

**Acceptance Criteria:**
- All tests pass: `pytest tests/ -v`
- Coverage >90%: `pytest --cov=src/bigfix_rolesync`
- Fixtures: temp_db_path, temp_config_dict, temp_config_file, temp_log_dir, temp_csv_file
- Test cases per file:
  - config_loader: valid, missing, type errors, env override
  - logging: JSON format, rotation, timestamps
  - schema: creation, idempotency, constraints, indexes
  - connection: WAL, foreign keys, context manager
  - CLI: all subcommands parse, help displays
  - validators: all checks pass/fail individually
  - audit_logger: file write, DB write, error handling

**Implementation Reference:**
- Use pytest with fixtures
- Mock file I/O and DB connections with unittest.mock
- Use tempfile for artifacts
- Coverage report: `pytest --cov=src --cov-report=html`

---

## Dependency Graph & Waves

```
Wave 1 (Parallel Foundation - 20h):
  1.1: Project Scaffold
  1.2: Config Loader
  1.3: Logging Infrastructure
  1.4: SQLite Schema

Wave 2 (Parallel - 12h):
  1.5: CLI Parser (→ 1.1)
  1.6: DB Connection Factory (→ 1.4)
  1.7: Config Validator (→ 1.2)

Wave 3 (Parallel - 8h):
  1.8: Main Entrypoint (→ 1.5, 1.6, 1.7)
  1.9: Audit Logger (→ 1.3, 1.6)

Wave 4 (Parallel - 6h):
  1.10: Reset-DB Command (→ 1.8, 1.6)
  1.11: Export-Audit Command (→ 1.8, 1.6)

Wave 5 (Sequential - 8h):
  1.12: Tests (→ all above)

Total: ~54 hours (7 days × 8h/day)
```

---

## Success Criteria Checklist

### Build & Packaging
- [ ] Project builds: `pip install -e .` succeeds
- [ ] No external dependencies
- [ ] Entry point works: `python -m bigfix_rolesync --help`
- [ ] README with venv setup instructions

### Configuration
- [ ] Config loads from `config/config.json` or environment
- [ ] Validation catches all errors in one report
- [ ] Sensitive fields never printed

### Database
- [ ] 4 tables created at startup
- [ ] Schema idempotent (safe to run twice)
- [ ] WAL mode enabled
- [ ] Foreign keys work
- [ ] All indexes present

### Logging
- [ ] JSON-per-line format with `ts`, `level`, `module`, `msg`, `ctx`
- [ ] 3 files: execution.log, audit.log, error.log
- [ ] Midnight rotation, 30-day retention

### CLI
- [ ] `run` subcommand works
- [ ] `validate` checks all infrastructure
- [ ] `reset-db` clears tables safely
- [ ] `export-audit` exports CSV

### Testing
- [ ] All tests pass
- [ ] Coverage >90%
- [ ] Integration test: config → DB → logging startup

---

## Risk & Mitigation

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|-----------|
| Python 3.11+ unavailable | Medium | High | Document requirement; provide venv script; test on Windows |
| WAL mode + network storage conflict | Low | High | Test WAL; fallback to journal if needed |
| Config error messages overwhelming | Medium | Medium | Collect all errors; report in single message |
| Windows log rotation issues | Low | Medium | Use stdlib handler; test on Windows |
| Path handling brittle | Medium | Medium | Use `pathlib.Path` throughout |

---

**Phase 1 Planning Complete**
**Next Step:** Execute Phase 1 with Wave 1 tasks in parallel
