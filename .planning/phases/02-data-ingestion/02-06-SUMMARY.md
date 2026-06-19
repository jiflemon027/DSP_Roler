---
phase: 02-data-ingestion
plan: "06"
subsystem: ingest
tags: [handle-run, pipeline-wiring, integration-test, coverage-gate, d-16, d-20, fun-01, nfr-01, nfr-02, nfr-03, wave-5]

requires:
  - phase: 02-data-ingestion
    plan: "03"
    provides: BigFixClient.fetch() → list[dict] with computer_id, user_name, snapshot_date
  - phase: 02-data-ingestion
    plan: "04"
    provides: AxoniousParser.parse() → list[dict] with email, userId, entraid, adGroups
  - phase: 02-data-ingestion
    plan: "05"
    provides: StagingManager + IdentityMatcher; ingest/__init__.py with all 5 exports

provides:
  - handle_run() Phase 2 pipeline: fetch → parse → load → match → D-20 log event
  - Single duckdb.connect(':memory:') in handle_run() passed to StagingManager + IdentityMatcher (D-16)
  - D-20 ingestion_complete structured INFO log event with 6 keys (event, bigfix_rows, axonious_rows, matched, unmatched, elapsed_sec)
  - 3 integration tests green (0 skipped): Wagga filtered, pipeline returns 0, D-20 event asserted
  - Coverage 93.51% >= 90% gate passed
  - Full suite: 151 tests, 0 skipped

affects:
  - Phase 3: Role engine can now assume DuckDB staging tables are populated by handle_run()
  - Phase 4: dry_run gating for dispatch will be added here; ingestion already runs in dry_run mode

tech-stack:
  added: []
  patterns:
    - "Single DuckDB connection in handle_run(): duckdb.connect(':memory:') once, passed to StagingManager + IdentityMatcher (D-16)"
    - "Per-stage try/except: each pipeline stage catches Exception, logs ERROR with ctx, prints to stderr, returns 1"
    - "D-20 structured INFO event: logger.info('ingestion_complete', extra={'ctx': {6-key dict}}) at pipeline completion"
    - "Token security: bigfix_api_token flows only to BigFixClient constructor, never to any logger call (NFR-03)"
    - "LoggerFactory._configured autouse reset: test fixture resets class-level flag for test isolation"
    - "Capture handler injection: patch LoggerFactory.configure to add in-memory handler for log event assertions"

key-files:
  created: []
  modified:
    - src/bigfix_rolesync/__main__.py
    - tests/test_ingest_integration.py
    - tests/test_main_handlers.py

key-decisions:
  - "dry_run mode does NOT skip ingestion — Phase 2 ingestion is read-only (no external mutation). dry_run gating of dispatch is Phase 4."
  - "Log capture via patched LoggerFactory.configure: LoggerFactory sets propagate=False so caplog cannot see records via root handler. We inject a custom ListHandler via a patched configure() instead."
  - "autouse fixture resets LoggerFactory._configured between integration tests to prevent test isolation breakage in test_logging_setup.py"
  - "matched count computed as bigfix_rows - unmatched (total records fetched minus those that went to stg_unmatched)"

requirements-completed: [FUN-01, FUN-01.1, FUN-01.2, FUN-01.3, FUN-01.4, FUN-01.5, NFR-01, NFR-02, NFR-03]

duration: 30min
completed: 2026-06-18
---

# Phase 2 Plan 06: Pipeline Wiring + Integration Tests Summary

**handle_run() Phase 2 pipeline: single duckdb.connect(':memory:') (D-16), fetch → parse → load → match, D-20 ingestion_complete INFO event, 3 integration tests green, 93.51% coverage**

## Performance

- **Duration:** ~30 min
- **Started:** 2026-06-18
- **Completed:** 2026-06-18
- **Tasks:** 2
- **Files modified:** 3 (1 modified production + 1 created integration tests + 1 modified handler tests)

## Accomplishments

### Task 1: Wire handle_run() + finalize ingest/__init__.py

- Confirmed `ingest/__init__.py` already had all 5 exports from plan 02-05 — no changes needed
- Modified `src/bigfix_rolesync/__main__.py`:
  - Added `import time`, `import duckdb`, and ingest imports (`BigFixClient`, `AxoniousParser`, `StagingManager`, `IdentityMatcher`)
  - Replaced scaffold `print("Pipeline complete (scaffold only...)")` with full Phase 2 pipeline:
    1. `staging_conn = duckdb.connect(":memory:")` — the ONE connection for the pipeline (D-16)
    2. `StagingManager(staging_conn).create_tables()` — 3 DuckDB staging tables + 3 indexes
    3. `BigFixClient(...).fetch()` → `staging.load_bigfix_computers()` (FUN-01.1/01.2)
    4. `AxoniousParser().parse(config["axonious_csv_path"])` → `staging.load_axonious_users()` (FUN-01.3/01.4)
    5. `IdentityMatcher().match(staging_conn, bf_records, ax_rows)` (FUN-01.5)
    6. Query `stg_unmatched` for unmatched count; compute matched = bigfix_rows - unmatched
    7. D-20: `logger.info("ingestion_complete", extra={"ctx": {6-key dict}})` at INFO level
  - Per-stage try/except with `logger.error`, `print(..., file=sys.stderr)`, `return 1` on failure
  - `staging_conn.close()` in `finally` block for reliable cleanup
  - `bigfix_api_token` never passed to any logger call (NFR-03)
  - `grep -c "duckdb.connect" __main__.py == 1` (D-16 single connection)
- Updated `tests/test_main_handlers.py`:
  - `TestHandleRun` and `TestMain` tests that call `handle_run()` now mock `BigFixClient.fetch`
  - Added `_write_ax_csv()` helper + `_AX_CSV_CONTENT` + `_BF_RECORDS` module-level test fixtures
  - Tests now write a real temp Axonious CSV and point config `axonious_csv_path` at it

### Task 2: Integration tests + coverage gate

- Implemented `tests/test_ingest_integration.py` — 3 tests, 0 skipped:
  - **`TestIngestPipeline::test_end_to_end_wagga_filtered`**: Direct pipeline with mocked `requests.Session`, real DuckDB via `staging_conn` fixture. Asserts: (1) no `Wagga` row in `stg_bigfix_computers`, (2) `jsmith` not in `stg_unmatched` (userId match), (3) `bjones` in `stg_unmatched` (not in Axonious CSV)
  - **`TestHandleRunIntegration::test_handle_run_pipeline`**: Full `handle_run()` via temp config + temp CSV, patched `BigFixClient.fetch`. Asserts exit code 0
  - **`TestHandleRunIntegration::test_ingestion_complete_log_event`**: Patches `LoggerFactory.configure` to inject a `_ListHandler` after file handlers are added. Asserts exactly 1 INFO record with `ctx.event == "ingestion_complete"` and all 6 D-20 keys present
- `autouse` fixture resets `LoggerFactory._configured = False` and removes handlers after each test
- **Coverage gate: 93.51% (>= 90%)**
- **Full suite: 151 passed, 0 skipped, 0 failures**

## Task Commits

| Task | Name | Commit | Type |
|------|------|--------|------|
| 1 | Wire handle_run() pipeline + D-20 event + fix TestHandleRun mocks | `b0c4746` | feat |
| 2 | Integration tests + coverage gate (93.51%) | `1885423` | feat |

## Files Created/Modified

- `src/bigfix_rolesync/__main__.py` — Phase 2 pipeline wiring (lines 1-220 modified):
  - `import time`, `import duckdb`, ingest imports added
  - `handle_run()` replaced scaffold with 7-step pipeline + D-20 event + error handling
- `tests/test_ingest_integration.py` — 3 integration tests (302 lines added, 20 removed):
  - `TestIngestPipeline.test_end_to_end_wagga_filtered`
  - `TestHandleRunIntegration.test_handle_run_pipeline`
  - `TestHandleRunIntegration.test_ingestion_complete_log_event`
  - `autouse` reset_logger_factory fixture
- `tests/test_main_handlers.py` — Updated to mock BigFixClient.fetch (197 lines added, 15 removed):
  - `_BF_RECORDS`, `_AX_CSV_CONTENT`, `_write_ax_csv()` test helpers
  - All `TestHandleRun` and `TestMain.test_main_run_*` tests now patch `BigFixClient.fetch`

## Decisions Made

- **dry_run does not skip ingestion:** Phase 2 ingestion is purely read-from-API + write-to-in-memory-DuckDB. No external mutation occurs. The plan comment documents this; dry_run gating of dispatch is Phase 4's responsibility.
- **Log capture via patched configure():** `LoggerFactory.configure()` sets `propagate = False` on the `bigfix_rolesync` logger, preventing pytest's caplog from receiving records via the root handler. The cleanest solution was to patch `configure()` to inject a custom `_ListHandler` after the file handlers are set up.
- **matched = bigfix_rows - unmatched:** Since every non-Wagga username either matches or goes to `stg_unmatched` (IdentityMatcher deduplicates by username), the matched count is `len(bf_records) - unmatched_count`. This avoids an extra DuckDB join query.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] TestHandleRun tests called handle_run() without mocking BigFixClient**
- **Found during:** Task 1 (running test_main_handlers.py after wiring handle_run())
- **Issue:** Pre-existing `test_run_with_valid_config_returns_0`, `test_run_dry_run_flag_returns_0`, `test_run_config_from_dry_run_in_config`, `test_main_run_exits_cleanly`, and `test_main_run_subcommand_config_flag` called `handle_run()` when it was a scaffold (returned 0 unconditionally). After wiring the real pipeline, these tests fail with `BigFix fetch error: HTTPSConnectionPool... NameResolutionError`
- **Fix:** Added `_BF_RECORDS`, `_AX_CSV_CONTENT`, `_write_ax_csv()` helpers. Updated all 5 tests to patch `BigFixClient.fetch` and write a real temp Axonious CSV to `config["axonious_csv_path"]`
- **Files modified:** `tests/test_main_handlers.py`
- **Commit:** `b0c4746`

**2. [Rule 1 - Bug] LoggerFactory._configured class flag breaks test isolation**
- **Found during:** Task 2 (running full suite; `test_logging_setup.py::test_configure_creates_log_dir` failed)
- **Issue:** Our integration tests call `handle_run()` which calls `factory.configure()` and sets `LoggerFactory._configured = True`. `test_logging_setup.py` (alphabetically after `test_ingest_integration.py`) then tries to instantiate a new `LoggerFactory` and call `configure()`, but it's a no-op due to `_configured=True`, so the log directory is never created and the assertion fails.
- **Fix:** Added `autouse` fixture in `test_ingest_integration.py` that resets `LoggerFactory._configured = False` and removes file handlers from the `bigfix_rolesync` logger after each test
- **Files modified:** `tests/test_ingest_integration.py`
- **Commit:** `1885423`

## Known Stubs

None — `handle_run()` is fully wired for Phase 2. Phase 3 (role engine) and Phase 4 (dispatch + dry_run gating) will extend `handle_run()` with additional pipeline stages.

## Threat Surface Scan

All three STRIDE threats from the plan's `<threat_model>` are mitigated:

| Threat ID | Category | Mitigation Status |
|-----------|----------|-------------------|
| T-02-06a | Information Disclosure (token logging) | Mitigated: `bigfix_api_token` flows only into `BigFixClient` constructor; zero `logger.*bigfix_api_token*` calls anywhere in `__main__.py` |
| T-02-06b | Tampering (separate DuckDB connections) | Mitigated: `grep -c "duckdb.connect" __main__.py == 1`; the single connection is passed to `StagingManager` and `IdentityMatcher` via constructor and method arg respectively |
| T-02-06c | Repudiation (missing audit) | Mitigated: D-20 `ingestion_complete` INFO event logged on every run with bigfix_rows, axonious_rows, matched, unmatched, elapsed_sec; asserted by `test_ingestion_complete_log_event` |

No new network endpoints, auth paths, file access patterns, or schema changes introduced.

---
*Phase: 02-data-ingestion*
*Completed: 2026-06-18*

## Self-Check: PASSED

Files verified:
- FOUND: src/bigfix_rolesync/__main__.py
- FOUND: tests/test_ingest_integration.py
- FOUND: tests/test_main_handlers.py

Commits verified:
- FOUND: b0c4746 (Task 1 — handle_run() pipeline + D-20 event)
- FOUND: 1885423 (Task 2 — integration tests + coverage gate)
