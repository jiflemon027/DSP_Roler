---
phase: 02-data-ingestion
plan: "05"
subsystem: ingest
tags: [duckdb, staging, identity-matcher, tdd, d-10, d-11, d-12, d-13, d-14, d-15, d-16, fun-01.5, nfr-01, wave-4]

requires:
  - phase: 02-data-ingestion
    plan: "01"
    provides: Wave 0 test stubs for test_staging.py and test_identity_matcher.py
  - phase: 02-data-ingestion
    plan: "03"
    provides: BigFixClient output format (computer_id, user_name, snapshot_date dicts)
  - phase: 02-data-ingestion
    plan: "04"
    provides: AxoniousParser output format (email, userId, entraid, adGroups dicts)

provides:
  - StagingManager class: create_tables() (3 tables + 3 indexes), load_bigfix_computers(), load_axonious_users() — all via executemany (NFR-01)
  - open_staging_db() context manager: sole duckdb.connect(':memory:') call in the module (D-16)
  - IdentityMatcher class: match() with three-strategy cascade (userId → email prefix → entraid prefix), case-sensitive (D-11), Wagga guard (D-12), bulk-insert unmatched (D-13)
  - ingest/__init__.py: all 5 exports (AxoniousParser, BigFixClient, IdentityMatcher, StagingManager, open_staging_db)
  - 10 passing tests across test_staging.py (4) and test_identity_matcher.py (6), 0 skipped

affects:
  - 02-06: handle_run() wires StagingManager + IdentityMatcher into the pipeline
  - Phase 3: Role engine queries stg_bigfix_computers and stg_axonious_users via the shared connection

tech-stack:
  added: []
  patterns:
    - "StagingManager DDL-as-module-constant: _DDL_STG_* strings + _DDL_INDEXES list, mirror of db/schema.py pattern"
    - "open_staging_db() contextmanager: sole duckdb.connect(':memory:') — all components receive this connection (D-16)"
    - "executemany with list of tuples: bulk-insert for stg_bigfix_computers and stg_axonious_users (NFR-01)"
    - "Extra column drop: load_axonious_users() uses r.get() for exactly 8 D-15 columns; adGroups_list and other extras ignored"
    - "Three-strategy lookup dicts: O(1) lookups by_userId, by_email_prefix, by_entraid_prefix built once per match() call"
    - "Seen-set deduplication: one stg_unmatched row per unique unmatched username regardless of how many computers logged it"
    - "Wagga defensive guard: check username == 'Wagga' before any strategy lookup (D-12)"

key-files:
  created:
    - src/bigfix_rolesync/ingest/staging.py
    - src/bigfix_rolesync/ingest/identity_matcher.py
  modified:
    - src/bigfix_rolesync/ingest/__init__.py
    - tests/test_staging.py
    - tests/test_identity_matcher.py

key-decisions:
  - "Single duckdb.connect(':memory:') in open_staging_db() only — StagingManager and IdentityMatcher both receive the connection as constructor/method parameter (D-16)"
  - "Extra Axonious columns (adGroups_list, etc.) dropped silently in load_axonious_users via r.get() for exactly 8 D-15 columns"
  - "Dedup via seen_usernames set in IdentityMatcher.match(): one stg_unmatched row per unique username, not per computer"
  - "6 tests in test_identity_matcher.py instead of 4 from plan stubs: added test_email_prefix_strategy and test_duplicate_unmatched_deduped for fuller coverage"

requirements-completed: [FUN-01.5, NFR-01]

duration: 15min
completed: 2026-06-15
---

# Phase 2 Plan 05: StagingManager + IdentityMatcher Summary

**DuckDB in-memory staging (3 tables, 3 indexes, executemany bulk load) and three-strategy case-sensitive identity matching (userId → email prefix → entraid prefix) with shared-connection enforcement (D-16) — 10 tests green**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-06-15T00:00:00Z
- **Completed:** 2026-06-15T00:15:00Z
- **Tasks:** 2
- **Files modified:** 5 (2 created production + 2 created tests + 1 modified)

## Accomplishments

- Created `src/bigfix_rolesync/ingest/staging.py` (143 lines):
  - `open_staging_db()` — sole `duckdb.connect(':memory:')` in the module; context manager yields the shared connection
  - `StagingManager.__init__(conn)` — stores shared connection, never calls duckdb.connect (D-16)
  - `create_tables()` — 3 DDL tables + 3 index statements from module-level string constants
  - `load_bigfix_computers()` + `load_axonious_users()` — executemany bulk-insert with bound `?` params (NFR-01, T-02-05a)
- Created `src/bigfix_rolesync/ingest/identity_matcher.py` (97 lines):
  - `IdentityMatcher.match(conn, bigfix_rows, axonious_rows)` — three-strategy cascade
  - Strategy 1: `by_userId[username]` — direct userId match
  - Strategy 2: `by_email_prefix[username]` — email stripped at `@`
  - Strategy 3: `by_entraid_prefix[username]` — entraid stripped at `@`
  - Case-sensitive throughout (D-11): no `.lower()` call anywhere in the file
  - Wagga guard: `if username == "Wagga": continue` (D-12)
  - Seen-set dedup: one `stg_unmatched` row per unique unmatched username
  - Unmatched bulk-inserted via `executemany`; one INFO summary log, no per-row WARNING (D-13)
  - Zero `duckdb.connect()` calls (D-16 enforced)
- Updated `ingest/__init__.py` to export all 5 symbols: AxoniousParser, BigFixClient, IdentityMatcher, StagingManager, open_staging_db
- Implemented + un-skipped `tests/test_staging.py`: 4 tests (table/index DDL, bigfix bulk load, axonious extras dropped, context manager)
- Implemented + un-skipped `tests/test_identity_matcher.py`: 6 tests (userId strategy, email prefix strategy, case-sensitive no-match, Wagga guard, unmatched persisted, dedup)
- All 10 tests pass, 0 skipped

## Task Commits

| Task | Name | Commit | Type |
|------|------|--------|------|
| 1 GREEN | StagingManager + open_staging_db + test_staging.py | `3cb7a71` | feat |
| 2 GREEN | IdentityMatcher + test_identity_matcher.py | `50c36da` | feat |

## TDD Gate Compliance

Wave 0 (plan 02-01) provided the RED gate (skipped stubs). This plan executes GREEN:
- GREEN gate task 1: `3cb7a71` — feat(02-05) StagingManager; 4 tests pass
- GREEN gate task 2: `50c36da` — feat(02-05) IdentityMatcher; 10 tests pass
- REFACTOR: Not needed — both implementations are clean

## Files Created/Modified

- `src/bigfix_rolesync/ingest/staging.py` — StagingManager + open_staging_db (143 lines):
  - Module-level DDL constants: `_DDL_STG_BIGFIX_COMPUTERS`, `_DDL_STG_AXONIOUS_USERS`, `_DDL_STG_UNMATCHED`, `_DDL_INDEXES`
  - `open_staging_db()`: contextmanager, `duckdb.connect(':memory:')`, try/finally close
  - `StagingManager`: constructor injects shared conn; `create_tables()`; `load_bigfix_computers()`; `load_axonious_users()`
- `src/bigfix_rolesync/ingest/identity_matcher.py` — IdentityMatcher (97 lines):
  - Module docstring references D-10..D-13
  - `LoggerFactory.get_logger("ingest.identity")` for structured logging
  - `match()`: builds 3 dicts, iterates bigfix_rows with Wagga guard + seen-set dedup + 3-strategy lookup
- `src/bigfix_rolesync/ingest/__init__.py` — All 5 exports now present
- `tests/test_staging.py` — 4 tests: TestStagingManagerCreateTables, TestStagingManagerLoad (2), TestOpenStagingDb
- `tests/test_identity_matcher.py` — 6 tests: test_three_strategies, test_email_prefix_strategy, test_case_sensitive_no_match, test_wagga_never_matched, test_unmatched_persisted, test_duplicate_unmatched_deduped

## Decisions Made

- **Extra Axonious columns dropped silently:** `load_axonious_users()` uses `r.get()` for exactly the 8 D-15 columns. The `adGroups_list` key (added by AxoniousParser) and any other extra CSV columns are never referenced — they are silently ignored.
- **Deduplication in IdentityMatcher:** The seen_usernames set records the first computer_id associated with an unmatched username. Subsequent BigFix rows with the same unmatched username are skipped (no additional `stg_unmatched` row created). This matches the plan's intent: "one stg_unmatched row per unique unmatched username".
- **6 tests instead of 4 in test_identity_matcher.py:** Added `test_email_prefix_strategy` (explicit strategy 2 coverage) and `test_duplicate_unmatched_deduped` (dedup coverage). The plan described 4 behaviors as stubs; 2 additional tests improve confidence without contradicting the plan.

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

None — both staging.py and identity_matcher.py are fully implemented and tested.

## Threat Surface Scan

All three STRIDE threats from the plan's `<threat_model>` are mitigated:

| Threat ID | Category | Mitigation Status |
|-----------|----------|-------------------|
| T-02-05a | Tampering (SQL injection) | Mitigated: all INSERT statements use `executemany` with `?` bound params; no value concatenated into SQL |
| T-02-05b | Information Disclosure (credentials in DuckDB) | Mitigated: only computer_id, user_name, email, userId, entraid, etc. stored; no api_token or password in any staging table |
| T-02-05c | Tampering (separate-connection data loss) | Mitigated: StagingManager and IdentityMatcher share one connection (D-16); grep confirms zero `duckdb.connect()` in identity_matcher.py; `open_staging_db()` is the only connection-creation site |

No new network endpoints, auth paths, file access patterns, or schema changes at trust boundaries introduced.

---
*Phase: 02-data-ingestion*
*Completed: 2026-06-15*

## Self-Check: PASSED

Files verified:
- FOUND: src/bigfix_rolesync/ingest/staging.py
- FOUND: src/bigfix_rolesync/ingest/identity_matcher.py
- FOUND: src/bigfix_rolesync/ingest/__init__.py
- FOUND: tests/test_staging.py
- FOUND: tests/test_identity_matcher.py

Commits verified:
- FOUND: 3cb7a71 (Task 1 - StagingManager + test_staging.py)
- FOUND: 50c36da (Task 2 - IdentityMatcher + test_identity_matcher.py)
