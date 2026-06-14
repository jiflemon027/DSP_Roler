---
phase: 02-data-ingestion
plan: "02"
subsystem: config
tags: [config, validation, duckdb, requests, tdd, d-09, d-07, d-14]

requires:
  - phase: 02-data-ingestion
    plan: "01"
    provides: Wave 0 test scaffold, conftest fixtures (staging_conn, sample_besapi_xml)

provides:
  - ConfigLoader validates axonious_csv_path, ssl_verify, bigfix_api_username (D-09)
  - bigfix_api_username classified as non-sensitive (NOT in _SENSITIVE_FIELDS)
  - requests>=2.32 and duckdb>=1.5 declared as runtime deps and importable
  - config.template.json updated with new required fields
  - VALID_CONFIG in conftest.py updated for fixture correctness

affects:
  - 02-03: BigFixClient and AxoniousParser can now import requests and duckdb
  - 02-03: ConfigLoader provides ssl_verify and bigfix_api_username for client construction
  - 02-04: IdentityMatcher and StagingManager can use duckdb.connect(':memory:')

tech-stack:
  added:
    - requests>=2.32 (runtime dependency, BigFix REST API HTTP client)
    - duckdb>=1.5 (runtime dependency, in-memory staging database)
  patterns:
    - "TDD: RED commit (failing tests) then GREEN commit (implementation) per task"
    - "Dict-driven validation: new fields in _REQUIRED_FIELDS automatically validated by existing loop"
    - "_SENSITIVE_FIELDS exclusion: bigfix_api_username intentionally absent (plain account name)"

key-files:
  created: []
  modified:
    - src/bigfix_rolesync/config/loader.py
    - tests/conftest.py
    - tests/test_config_loader.py
    - config/config.template.json
    - pyproject.toml

key-decisions:
  - "bigfix_api_username added to _REQUIRED_FIELDS but NOT _SENSITIVE_FIELDS (D-09: plain account name)"
  - "No env-var override for bigfix_api_username (D-09: config.json only)"
  - "requests>=2.32 and duckdb>=1.5 as lower-bound pins (RESEARCH Package Legitimacy Audit: both [OK])"
  - "TDD cycle: RED commit (ec6089e) then GREEN commit (f03ad57) — gates clearly separated"
  - "axonious_csv_path was already in VALID_CONFIG before this plan; ssl_verify and bigfix_api_username added"

requirements-completed: [FUN-01.1, NFR-03]

duration: 3min
completed: 2026-06-14T15:58:00Z
---

# Phase 2 Plan 02: ConfigLoader Extension + Runtime Dependencies Summary

**Three new required config fields (D-09) validated; requests + duckdb declared as runtime dependencies and importable — Wave 3 can build against them**

## Performance

- **Duration:** ~3 min
- **Started:** 2026-06-14T15:54:30Z
- **Completed:** 2026-06-14T15:58:00Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Extended `_REQUIRED_FIELDS` with `axonious_csv_path` (str), `ssl_verify` (bool), `bigfix_api_username` (str) per D-09
- Confirmed `bigfix_api_username` excluded from `_SENSITIVE_FIELDS` (plain Windows service account name, not a secret)
- No env-var override added for `bigfix_api_username` (config.json only, D-09)
- Updated `config/config.template.json` with `bigfix_api_username` and `ssl_verify` entries near BigFix block
- Updated `tests/conftest.py` VALID_CONFIG with `ssl_verify: True` and `bigfix_api_username: "svc_bigfix_rolesync"` so all existing tests remain valid
- Added 6 new targeted tests in `TestPhase2RequiredFields` class; all 24 config-loader tests pass
- Changed `pyproject.toml` `dependencies = []` to `["requests>=2.32", "duckdb>=1.5"]` per D-07/D-14
- Verified: `import requests, duckdb` exits 0; DuckDB in-memory connection + DDL functional
- Full Phase 1 suite still green: `pytest tests/test_config_loader.py tests/test_validators.py` → 41/41 pass

## Task Commits

| Task | Name | Commit | Type |
|------|------|--------|------|
| 1 RED | Add failing tests for three required config fields | `ec6089e` | test |
| 1 GREEN | Add three required config fields to ConfigLoader | `f03ad57` | feat |
| 2 | Add requests + duckdb as runtime dependencies | `3088536` | chore |

## TDD Gate Compliance

- RED gate: `ec6089e` — test(02-02) commit with 4 failing tests (fields not yet in _REQUIRED_FIELDS)
- GREEN gate: `f03ad57` — feat(02-02) commit; all 6 new tests pass, 24/24 total
- REFACTOR: No cleanup needed — dict-driven validation required only a dict addition

## Files Created/Modified

- `src/bigfix_rolesync/config/loader.py` — Added `axonious_csv_path`, `ssl_verify`, `bigfix_api_username` to `_REQUIRED_FIELDS`; D-09 docstring reference; no changes to `_SENSITIVE_FIELDS` or `_ENV_OVERRIDES`
- `tests/conftest.py` — VALID_CONFIG extended with `ssl_verify: True` and `bigfix_api_username: "svc_bigfix_rolesync"`
- `tests/test_config_loader.py` — Added `TestPhase2RequiredFields` class with 6 new tests
- `config/config.template.json` — Added `bigfix_api_username` and `ssl_verify` fields
- `pyproject.toml` — Changed `dependencies = []` to `["requests>=2.32", "duckdb>=1.5"]`

## Decisions Made

- Used dict-driven `_REQUIRED_FIELDS` pattern: no logic changes to `_validate()` needed — the existing `isinstance` loop handles the new `bool` type for `ssl_verify` automatically
- Placed `axonious_csv_path`, `ssl_verify`, and `bigfix_api_username` in a commented block at the end of `_REQUIRED_FIELDS` to clearly mark them as Phase 2 additions

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

None — all fields are fully implemented and tested.

## Threat Surface Scan

No new network endpoints, auth paths, file access patterns, or schema changes at trust boundaries introduced in this plan. The `bigfix_api_username` field is a plain account name exposed in logs via `safe_repr()` — this is intentional per D-09 (not a secret). T-02-02a mitigation (token redaction) confirmed intact: `_SENSITIVE_FIELDS = {"bigfix_api_token"}` unchanged.

## Issues Encountered

- Module cache caused the 4 tests to fail even after `loader.py` was updated — resolved by re-running `pip install -e .` to refresh the editable install registration. No code changes required.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- Wave 2 plan 02-03 (BigFixClient + AxoniousParser + StagingManager) can begin immediately
- `requests` and `duckdb` are importable — Wave 3 production modules can `import requests, duckdb` without guards
- `ConfigLoader` provides `ssl_verify` and `bigfix_api_username` to `BigFixClient` constructor
- All conftest.py fixtures including `staging_conn` are duckdb-ready

---
*Phase: 02-data-ingestion*
*Completed: 2026-06-14*

## Self-Check: PASSED

Files verified:
- FOUND: src/bigfix_rolesync/config/loader.py
- FOUND: tests/conftest.py
- FOUND: tests/test_config_loader.py
- FOUND: config/config.template.json
- FOUND: pyproject.toml

Commits verified:
- FOUND: ec6089e (Task 1 RED - failing tests)
- FOUND: f03ad57 (Task 1 GREEN - implementation)
- FOUND: 3088536 (Task 2 - runtime dependencies)
