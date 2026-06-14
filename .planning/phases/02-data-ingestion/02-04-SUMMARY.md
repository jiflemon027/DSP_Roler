---
phase: 02-data-ingestion
plan: "04"
subsystem: ingest
tags: [axonious, csv, parser, tdd, encoding, d-17, d-18, d-19, fun-01.3, fun-01.4]

requires:
  - phase: 02-data-ingestion
    plan: "02"
    provides: requests + duckdb runtime deps; ConfigLoader with axonious_csv_path field

provides:
  - AxoniousParser class: parse() returning list[dict] with trimmed values, raw adGroups string, adGroups_list
  - src/bigfix_rolesync/ingest/ package skeleton (__init__.py + axonious_parser.py)
  - 4 parser tests green, 0 skipped in test_axonious_parser.py

affects:
  - 02-05: StagingManager.load_axonious_users() consumes the list[dict] from AxoniousParser.parse()
  - 02-06: handle_run() wires AxoniousParser into the pipeline
  - ingest/__init__.py: will be extended by 02-03/02-05 to export BigFixClient, StagingManager, IdentityMatcher

tech-stack:
  added: []
  patterns:
    - "csv.DictReader with utf-8-sig -> cp1252 encoding fallback (RESEARCH Pitfall 3)"
    - "Required-field validation: collect missing fields as list, skip + WARNING with row number + field names in message"
    - "adGroups dual-key pattern: raw string under 'adGroups', split list under 'adGroups_list'"
    - "LoggerFactory.get_logger('ingest.axonious') for structured JSON logging"
    - "TDD cycle: RED (80c65d5) -> GREEN (ebbbe13)"

key-files:
  created:
    - src/bigfix_rolesync/ingest/__init__.py
    - src/bigfix_rolesync/ingest/axonious_parser.py
  modified:
    - tests/test_axonious_parser.py

key-decisions:
  - "Warning message includes field name in message text (not just in ctx) so caplog.records message assertions work"
  - "ingest/__init__.py exports only AxoniousParser in this plan; 02-03/02-05 add the other exports"
  - "Editable install (pip install -e .) required after creating new package directories due to Python module cache"

requirements-completed: [FUN-01.3, FUN-01.4]

duration: 5min
completed: 2026-06-14T16:08:57Z
---

# Phase 2 Plan 04: AxoniousParser Implementation Summary

**AxoniousParser with utf-8-sig/cp1252 encoding fallback, required-field skip+warn (D-18), whitespace trim/case-preserve (D-19), and raw pipe adGroups with split list (D-17) — 4 tests green**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-06-14T16:03:51Z
- **Completed:** 2026-06-14T16:08:57Z
- **Tasks:** 2
- **Files modified:** 3 (1 modified + 2 created)

## Accomplishments

- Created `src/bigfix_rolesync/ingest/` package with `__init__.py` (exports AxoniousParser) and `axonious_parser.py` (full implementation)
- Implemented TDD RED/GREEN cycle: RED commit with failing stubs, GREEN commit with passing implementation
- `AxoniousParser.parse()` handles:
  - utf-8-sig encoding first (handles UTF-8 with or without BOM); cp1252 fallback for Windows exports
  - Required-field validation: rows missing email OR title skipped with WARNING (row number + field name in message)
  - Whitespace trimming on all string values; case preserved (D-19)
  - Raw pipe string preserved in "adGroups"; split list in "adGroups_list" (D-17)
  - FileNotFoundError raised for non-existent path
- Un-skipped all 4 test stubs from Wave 0 with full assertions
- All 4 parser tests pass, 0 skipped

## Task Commits

| Task | Name | Commit | Type |
|------|------|--------|------|
| 1 RED | Add failing tests for AxoniousParser | `80c65d5` | test |
| 1 GREEN | Implement AxoniousParser | `ebbbe13` | feat |

Note: Task 2 (test suite implementation) was executed as part of the TDD RED phase — the test file was written before the implementation per TDD protocol.

## TDD Gate Compliance

- RED gate: `80c65d5` — test(02-04) commit with 4 failing tests (NotImplementedError stub)
- GREEN gate: `ebbbe13` — feat(02-04) commit; all 4 tests pass
- REFACTOR: Not needed — implementation is clean

## Files Created/Modified

- `src/bigfix_rolesync/ingest/__init__.py` — Package init; exports AxoniousParser; docstring notes that BigFixClient, StagingManager, IdentityMatcher are added by parallel plans
- `src/bigfix_rolesync/ingest/axonious_parser.py` — AxoniousParser class (137 lines); module docstring references D-17/D-18/D-19; uses LoggerFactory; encoding fallback loop; _process_row() helper
- `tests/test_axonious_parser.py` — 4 tests in 2 classes (TestAxoniousParserParse, TestAxoniousParserValidation); _make_csv() helper; caplog.at_level assertions for WARNING tests

## Decisions Made

- Warning log message includes the field name as a string in the message text (not just in `ctx`), so `caplog.records[i].message` assertions in tests work correctly. The `ctx` dict also contains the structured data for machine parsing.
- `ingest/__init__.py` exports only `AxoniousParser` for now. Plans 02-03 and 02-05 will add `BigFixClient`, `StagingManager`, `open_staging_db`, and `IdentityMatcher` when those modules are implemented and merged.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Warning log message didn't include field name in text**
- **Found during:** Task 1 GREEN phase
- **Issue:** Initial implementation logged `"Skipping CSV row"` with field names only in `extra={"ctx": {"missing": [...]}}`. Test assertion `assert any("email" in r.message ...)` failed because `r.message` is the log message text, not ctx.
- **Fix:** Changed to `f"Skipping CSV row {lineno}: missing required fields {missing}"` — field names now appear in the message text. ctx still contains structured data for machine parsing.
- **Files modified:** `src/bigfix_rolesync/ingest/axonious_parser.py`
- **Commit:** `ebbbe13` (included in GREEN commit)

**2. [Rule 3 - Blocking] Editable install pointed to wrong worktree**
- **Found during:** Task 1 GREEN phase
- **Issue:** A parallel agent (02-03 in `worktree-agent-a4aece43bc60032c3`) had changed the global editable install to point at its worktree. This caused `pytest.importorskip("bigfix_rolesync.ingest.axonious_parser")` to skip the entire test module.
- **Fix:** Re-ran `pip install -e .` from the current worktree directory before each test run. This is expected behavior in a shared-Python parallel execution environment.
- **Impact:** Must run `pip install -e .` before tests when verifying this plan in isolation.

## Known Stubs

None — all functionality is fully implemented and tested.

## Threat Surface Scan

No new network endpoints, auth paths, or trust boundaries introduced. `AxoniousParser` reads from an operator-configured file path (not external input). CSV values are returned as plain Python dicts — DuckDB binding (plan 02-05) uses parameterized queries, preventing formula injection (T-02-04a mitigation). Path is resolved via `Path(csv_path)` with existence check (T-02-04b mitigated). Large files are handled row-by-row via `csv.DictReader` (T-02-04c mitigated).

## Issues Encountered

- Parallel worktree editable install race condition: mitigated by running `pip install -e .` before tests (see Deviation 2 above).

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- `AxoniousParser.parse()` returns `list[dict]` ready for `StagingManager.load_axonious_users()` (plan 02-05)
- `ingest/__init__.py` is ready to receive additional exports from plans 02-03 and 02-05
- FUN-01.3 and FUN-01.4 requirements satisfied

---
*Phase: 02-data-ingestion*
*Completed: 2026-06-14*
