# Phase 1: Foundation - Context

**Gathered:** 2026-06-10
**Status:** Ready for planning

<domain>
## Phase Boundary

Build the foundational skeleton that all downstream phases depend on: Python project scaffold, SQLite database schema (4 tables), audit and file logging infrastructure, configuration management with secret handling, and a CLI entrypoint with 4 subcommands. No data ingestion, no role logic, no BigFix API calls — infrastructure only.

</domain>

<decisions>
## Implementation Decisions

### Logging
- **D-01:** Use stdlib `logging` with a custom JSON formatter. Zero new dependencies — required for 'self-contained on Root Server' constraint.
- **D-02:** Log format is JSON-per-line: `{"ts": "...", "level": "INFO", "module": "...", "msg": "...", "ctx": {...}}`. Machine-parseable and grep-friendly.
- **D-03:** Three log files — `execution.log`, `audit.log`, `error.log` — each using `TimedRotatingFileHandler` with `when='midnight'`, `backupCount=30` (30 days retention).

### Config & Secrets
- **D-04:** `config.json` lives in `config/config.json` relative to the project root. Path is resolved relative to the install root at startup; no CLI flag required.
- **D-05:** Sensitive fields (`BIGFIX_TOKEN`, `BIGFIX_DB_PATH`) can be overridden by environment variables using `os.getenv()` — no dotenv dependency. Non-sensitive fields (log level, CSV path, schedule) stay in config.json. Env var wins if both are present.
- **D-06:** Config validation on startup collects ALL errors before exiting — reports every missing/invalid field in a single message so operators fix everything in one edit.

### SQLite Schema
- **D-07:** Raw DDL approach — `CREATE TABLE IF NOT EXISTS` statements run on every startup. No Alembic, no migration framework. Phase 5's schema migration test validates idempotency (safe to run DDL twice on an existing DB).
- **D-08:** SQLite DB file defaults to `data/rolesync.db` relative to project root. Path is configurable via `config.json` `db_path` field (overridable by `BIGFIX_DB_PATH` env var per D-05).
- **D-09:** WAL mode enabled on every DB connection: `PRAGMA journal_mode=WAL`. Enables non-blocking reads during writes. Set immediately after `sqlite3.connect()`.

### Dry-run Mode
- **D-10:** `--dry-run` blocks BigFix API dispatch only. All DB writes still happen (results table, audit log). Audit log records skipped dispatches with `status='DRY_RUN'`. This means dry-run gives a complete preview of what would be dispatched without touching endpoints.
- **D-11:** Dry-run can be activated by CLI flag (`bigfix-rolesync run --dry-run`) OR `config.json` field (`dry_run: true`). CLI flag takes precedence; config field allows a persistent staging environment.

### Claude's Discretion
- CLI framework library choice (argparse vs. click vs. typer) — standard Python CLI tooling; Claude selects appropriate for team familiarity and zero-dep preference.
- SQLite PRAGMA for foreign key enforcement (`PRAGMA foreign_keys=ON`) — Claude decides whether to enable.
- `reset-db` command safety (confirmation prompt requirement) — Claude decides based on destructive-action best practices.
- Specific index names and covering index choices beyond what ROADMAP.md specifies.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Charter & Requirements
- `.planning/PROJECT.md` — Project vision, architecture diagram, tech stack rationale, team structure
- `.planning/REQUIREMENTS.md` — Functional (FUN-01 to FUN-07) and non-functional (NFR-01 to NFR-06) requirements
- `.planning/ROADMAP.md` §Phase 1 — Detailed deliverables list (project structure, schema tables, CLI subcommands, success criteria)

### Phase 1 Requirements Coverage
- FUN-02: Role definition storage (SQLite `role_definitions` + `role_rules` tables)
- FUN-06: Audit logging (SQLite `audit_log` table + file-based logs)
- NFR-04: Self-contained, operational (no external DB, no internet, Windows-native)
- NFR-05: Maintainability, tests (>90% coverage gate for Phase 1 code)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- None — clean slate project, no existing code.

### Established Patterns
- None yet — Phase 1 establishes the patterns all downstream phases follow.

### Integration Points
- `src/db/schema.py` (to be created) — Phase 2 will import the `get_connection()` factory and expect the 4 tables to exist.
- `src/config/loader.py` (to be created) — All phases import config; the secret-override pattern (D-05) must be consistent.
- `src/logging/setup.py` (to be created) — All phases call the logger setup; the JSON format (D-02) must be stable.
- `src/cli/main.py` (to be created) — The `run` subcommand is the integration point for Phases 2–4 pipeline wiring.

</code_context>

<specifics>
## Specific Ideas

- The `validate` CLI subcommand should check: config file parseable, required fields present, DB file writable (or creatable), BigFix API reachable (ping), Axonious CSV path exists. This makes onboarding new environments fast.
- Audit log entries written to `audit.log` (file) AND `audit_log` SQLite table — dual write for redundancy. The SQLite copy is queryable; the file copy is the immutable audit record.
- `export-audit` subcommand dumps `audit_log` to CSV; should support `--since YYYY-MM-DD` and `--role ROLE_NAME` filters even in Phase 1 scaffolding (even if data is empty).

</specifics>

<deferred>
## Deferred Ideas

- Alembic migration framework — considered for schema evolution but deferred. If schema needs to change in Phase 5+, revisit then. For MVP, `CREATE TABLE IF NOT EXISTS` idempotency is sufficient.
- Read-only UI/dashboard — out of scope per PROJECT.md. Future Phase 6 possibility.
- Multi-environment config (dev/staging/prod profiles) — not needed for daily-scheduled single-environment deployment.
- Python-dotenv — considered for secret loading but rejected in favour of raw `os.getenv()` to stay dependency-free.

</deferred>

---

*Phase: 1-Foundation*
*Context gathered: 2026-06-10*
