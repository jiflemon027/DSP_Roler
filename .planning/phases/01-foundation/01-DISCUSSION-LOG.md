# Phase 1: Foundation - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-06-10
**Phase:** 1-Foundation
**Areas discussed:** Logging library, Config & secrets structure, SQLite migration strategy, Dry-run scope

---

## Logging Library

| Option | Description | Selected |
|--------|-------------|----------|
| stdlib logging | Built-in logging with custom JSON formatter. Zero new dependencies, fits self-contained constraint. | ✓ |
| structlog | Purpose-built structured logging, cleaner field API, adds one dependency. | |
| loguru | Simplest setup, built-in rotation, but less control over JSON structure. | |

**User's choice:** stdlib logging

---

### Logging Format

| Option | Description | Selected |
|--------|-------------|----------|
| JSON per line | `{"ts": "...", "level": "INFO", "module": "...", "msg": "...", "ctx": {...}}` — machine-parseable. | ✓ |
| Key=value pairs | Human-readable inline format. Harder to parse programmatically. | |
| Hybrid (human console, JSON file) | Best of both but more setup. | |

**User's choice:** JSON per line

---

### Log Rotation

| Option | Description | Selected |
|--------|-------------|----------|
| Daily rotation, keep 30 days | TimedRotatingFileHandler midnight, backupCount=30. Consistent with daily execution rhythm. | ✓ |
| Daily rotation, keep 90 days | Aligns with 90-day results table retention. More disk. | |
| Size-based (10MB, keep 10) | RotatingFileHandler. Harder to correlate to specific execution dates. | |

**User's choice:** Daily rotation, keep 30 days

---

## Config & Secrets Structure

### Config Location

| Option | Description | Selected |
|--------|-------------|----------|
| config/ subdirectory, hardcoded relative path | config/config.json relative to project root. Simple, predictable for scheduled task. | ✓ |
| --config CLI flag | Flexible but requires flag on every invocation. | |
| BIGFIX_CONFIG_PATH env var with fallback | Best of both, slightly more complex. | |

**User's choice:** config/ subdirectory, hardcoded relative to install root

---

### Sensitive Fields

| Option | Description | Selected |
|--------|-------------|----------|
| Env vars override config.json for sensitive fields only | BIGFIX_TOKEN + BIGFIX_DB_PATH via os.getenv(); other fields stay in config.json. | ✓ |
| ALL fields overridable via BIGFIX_* prefix | Full override, clean convention, more merge logic to implement. | |
| Sensitive fields MUST be env vars (error if in config.json) | Strictest security but surprising for new users. | |

**User's choice:** Env vars override config.json for sensitive fields only (raw os.getenv, no dotenv)

---

### Validation Failure Behavior

| Option | Description | Selected |
|--------|-------------|----------|
| Collect all errors, exit once with full list | Operator fixes everything in one edit. | ✓ |
| Exit on first error | Simpler, frustrating if multiple fields wrong. | |
| Warn for non-critical, exit for blocking | More nuanced, requires defining criticality upfront. | |

**User's choice:** Collect all errors, exit with full list

---

## SQLite Migration Strategy

### Schema Creation Approach

| Option | Description | Selected |
|--------|-------------|----------|
| Raw DDL: CREATE TABLE IF NOT EXISTS on startup | Simple, zero deps, idempotent. Phase 5 tests for idempotency. | ✓ |
| Alembic migrations | Versioned history, rollback paths. Adds dependency + learning curve. | |
| Schema version table + manual migration scripts | Alembic-lite: more control than raw DDL, less complexity than Alembic. | |

**User's choice:** Raw DDL on startup

---

### DB File Location

| Option | Description | Selected |
|--------|-------------|----------|
| data/rolesync.db relative to project root | Predictable, .gitignored, configurable via config.json. | ✓ |
| %APPDATA%\BigFixRoleSync\ | Standard Windows convention, survives reinstalls. More complex path construction. | |
| Same directory as config.json | Simple mental model but couples config and data storage. | |

**User's choice:** data/rolesync.db relative to project root

---

### WAL Mode

| Option | Description | Selected |
|--------|-------------|----------|
| Enable WAL mode (PRAGMA journal_mode=WAL) | Better concurrent read performance, non-blocking reads during writes. | ✓ |
| Default journal mode (DELETE) | SQLite default, sufficient for single-process daily task. | |

**User's choice:** Enable WAL mode

---

## Dry-run Scope

### What Does --dry-run Block?

| Option | Description | Selected |
|--------|-------------|----------|
| Block API dispatch only — DB writes still happen | Full pipeline runs; dispatch skipped; audit_log records status='DRY_RUN'. | ✓ |
| Block all external side effects (dispatch + DB writes) | Nothing persists; completely safe; can't inspect dry-run results in DB afterward. | |
| Configurable per table | Maximum flexibility but complex and overkill for MVP. | |

**User's choice:** Block API dispatch only — DB writes still happen

---

### How Is Dry-run Activated?

| Option | Description | Selected |
|--------|-------------|----------|
| CLI flag only: --dry-run | Explicit, can't accidentally enable from config. | |
| CLI flag OR config.json field (dry_run: true) | Allows persistent staging environment; risk of accidental prod config setting. | ✓ |
| CLI flag OR env var BIGFIX_DRY_RUN=1 | Useful for CI pipelines. | |

**User's choice:** CLI flag OR config.json field (dry_run: true)

---

## Claude's Discretion

- CLI framework library (argparse vs. click vs. typer) — Claude selects based on zero-dep preference
- SQLite PRAGMA foreign_keys=ON — Claude decides whether to enable
- `reset-db` command confirmation prompt — Claude decides based on destructive-action best practices
- Specific index names and covering index details beyond ROADMAP.md spec

## Deferred Ideas

- Alembic migration framework — deferred, revisit in Phase 5+ if schema needs to evolve
- Read-only UI/dashboard — out of scope, possible Phase 6
- Multi-environment config profiles (dev/staging/prod)
- python-dotenv — rejected in favour of raw os.getenv() to stay dependency-free
