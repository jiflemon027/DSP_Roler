---
phase: 02-data-ingestion
plan: "01"
subsystem: testing
tags: [pytest, duckdb, fixtures, wave-0, tdd, bigfix, axonious]

requires:
  - phase: 01-foundation
    provides: pytest infrastructure, conftest.py fixture pattern, test grouping conventions

provides:
  - Wave 0 (Nyquist) test scaffold: 5 test files with skipped stubs for every Phase 2 behavior
  - conftest.py fixtures: staging_conn, sample_besapi_xml, sample_axonious_csv
  - SAMPLE_BESAPI_XML module-level constant for reuse in integration tests
  - Fixed temp_csv_file fixture: adGroups now pipe-delimited per D-17

affects:
  - 02-02: BigFix client implementation un-skips test_bigfix_client.py stubs
  - 02-03: Axonious parser + staging implementation un-skips test_axonious_parser.py + test_staging.py
  - 02-04: Identity matcher + integration un-skips test_identity_matcher.py + test_ingest_integration.py

tech-stack:
  added: []
  patterns:
    - "pytest.importorskip at module level: collection succeeds even when production modules absent"
    - "SAMPLE_BESAPI_XML module-level constant: shared across test files via conftest"
    - "staging_conn fixture: DuckDB in-memory, importorskip-guarded for Wave 1 safety"

key-files:
  created:
    - tests/test_bigfix_client.py
    - tests/test_axonious_parser.py
    - tests/test_staging.py
    - tests/test_identity_matcher.py
    - tests/test_ingest_integration.py
  modified:
    - tests/conftest.py

key-decisions:
  - "pytest.importorskip at module level (not pytest.mark.skip per-test) so collection never errors before Wave 3 installs deps"
  - "staging_conn fixture added to conftest.py (not per-test-file) so all test files share it via injection"
  - "SAMPLE_BESAPI_XML defined as module-level constant in conftest.py for reuse by test_ingest_integration.py and test_bigfix_client.py"
  - "temp_csv_file fixture fixed: adGroups delimiter changed from semicolon to pipe per D-17"

patterns-established:
  - "Wave 0 stub pattern: @pytest.mark.skip(reason='Wave N implements') + pass body"
  - "Class grouping per subject: TestBigFixClientAuth, TestBigFixClientFetch, TestBigFixClientRetry"
  - "Module-level importorskip guard: collection exits gracefully before any production module exists"

requirements-completed: [FUN-01, FUN-01.1, FUN-01.2, FUN-01.3, FUN-01.4, FUN-01.5, NFR-02, NFR-03]

duration: 8min
completed: 2026-06-14
---

# Phase 2 Plan 01: Wave 0 Test Scaffold Summary

**pytest.importorskip-guarded stub files for all 10 Phase 2 test behaviors across 5 modules, plus staging_conn/sample_besapi_xml/sample_axonious_csv conftest fixtures**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-06-14T00:00:00Z
- **Completed:** 2026-06-14T00:08:00Z
- **Tasks:** 2
- **Files modified:** 6 (1 modified + 5 created)

## Accomplishments

- Created 5 test stub files covering all 10 VALIDATION.md behaviors (auth, parse, retry, CSV, DDL, load, identity, integration)
- Added 3 new conftest fixtures: `staging_conn` (DuckDB in-memory), `sample_besapi_xml` (BESAPI XML with jsmith|bjones + Wagga), `sample_axonious_csv` (pipe-delimited CSV)
- Fixed `temp_csv_file` fixture: adGroups delimiter corrected from `GroupA;GroupB` to `GroupA|GroupB` per D-17
- Full suite collects at 119 tests (Phase 1) + 5 module-skipped stubs, zero errors

## Task Commits

Each task was committed atomically:

1. **Task 1: Add Phase 2 shared fixtures to conftest.py** - `8a589f6` (feat)
2. **Task 2: Create five test stub files with skipped stubs** - `65c0d54` (test)

**Plan metadata:** (docs commit follows)

## Files Created/Modified

- `tests/conftest.py` — Added staging_conn, sample_besapi_xml, sample_axonious_csv fixtures; fixed temp_csv_file pipe delimiter; added SAMPLE_BESAPI_XML module constant
- `tests/test_bigfix_client.py` — Stubs: test_auth_header, test_token_not_logged (NFR-03.1), test_fetch_parses_tuples, test_wagga_filtered (FUN-01.2), test_retry_on_503, test_max_retries_raises (NFR-02.2)
- `tests/test_axonious_parser.py` — Stubs: test_parse_valid_csv, test_adgroups_split (FUN-01.3), test_skip_missing_email, test_skip_missing_title (FUN-01.4)
- `tests/test_staging.py` — Stubs: test_create_tables (FUN-01.5 DDL), test_load_bigfix, test_load_axonious (FUN-01.5)
- `tests/test_identity_matcher.py` — Stubs: test_three_strategies (D-10), test_case_sensitive_no_match (D-11), test_wagga_never_matched (D-12), test_unmatched_persisted (D-13)
- `tests/test_ingest_integration.py` — Stubs: test_handle_run_pipeline, test_end_to_end_wagga_filtered, test_ingestion_complete_log_event (D-20)

## Decisions Made

- Used `pytest.importorskip` at module level (rather than `@pytest.mark.skip` per function) so that `--collect-only` exits 0 even before Wave 3 installs duckdb/requests. When modules are importorskip-skipped, pytest reports them as "5 skipped" at collection time — correct behavior.
- Added `staging_conn` fixture to `conftest.py` so it is shared across all 5 test modules via dependency injection, following PATTERNS.md recommendation.
- Wrapped the `duckdb.connect(":memory:")` inside `staging_conn` with `pytest.importorskip("duckdb")` so the fixture itself doesn't break collection before duckdb is installed.

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

All stubs are intentional and tracked. Every stub is decorated with `@pytest.mark.skip(reason="Wave N implements")`. They will be un-skipped by later plans:

| File | Wave that un-skips | Requirement |
|------|--------------------|-------------|
| test_bigfix_client.py (6 stubs) | 02-03 | FUN-01.1, FUN-01.2, NFR-02.2, NFR-03.1 |
| test_axonious_parser.py (4 stubs) | 02-03 | FUN-01.3, FUN-01.4 |
| test_staging.py (3 stubs) | 02-03 | FUN-01.5 |
| test_identity_matcher.py (4 stubs) | 02-04 | D-10, D-11, D-12, D-13 |
| test_ingest_integration.py (3 stubs) | 02-05 | FUN-01, D-20 |

These stubs are the purpose of this plan — they are NOT incomplete work. The test contract is established; Wave 3+ plans implement against it.

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- Wave 0 test contract complete; all 5 test files ready to receive real implementations
- Plan 02-02 can begin immediately: add `requests` and `duckdb` to `pyproject.toml` dependencies
- Plan 02-03 implements BigFixClient, AxoniousParser, StagingManager — un-skips 13 stubs
- Plan 02-04 implements IdentityMatcher + handle_run pipeline — un-skips 7 stubs

---
*Phase: 02-data-ingestion*
*Completed: 2026-06-14*

## Self-Check: PASSED

Files verified:
- FOUND: tests/conftest.py
- FOUND: tests/test_bigfix_client.py
- FOUND: tests/test_axonious_parser.py
- FOUND: tests/test_staging.py
- FOUND: tests/test_identity_matcher.py
- FOUND: tests/test_ingest_integration.py

Commits verified:
- FOUND: 8a589f6 (Task 1 - conftest.py fixtures)
- FOUND: 65c0d54 (Task 2 - five test stub files)
