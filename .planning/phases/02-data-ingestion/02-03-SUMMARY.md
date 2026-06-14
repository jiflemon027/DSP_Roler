---
phase: 02-data-ingestion
plan: "03"
subsystem: ingest
tags: [bigfix, http-client, xml-parsing, retry, tdd, nfr-03, security, wave-3]

requires:
  - phase: 02-data-ingestion
    plan: "02"
    provides: requests>=2.32 importable, duckdb>=1.5 importable, ConfigLoader provides ssl_verify + bigfix_api_username

provides:
  - BigFixClient class with HTTP Basic Auth via requests.Session (D-02)
  - fetch() POSTing verbatim D-04 relevance to /api/query, returning list[dict] (D-03)
  - BESAPI XML tuple parsing with xml.etree.ElementTree (D-01)
  - Wagga placeholder filtering at tuple-level and split-level (D-05)
  - Manual exponential backoff retry loop: 1s/2s capped at 60s, 3 attempts (D-08)
  - ssl_verify=False warning at construction (D-06, T-02-03b)
  - Token never stored in logged attribute (NFR-03.1, T-02-03a)
  - ingest/__init__.py: package marker with BigFixClient re-export (partial; finalized in 02-06)
  - 9 passing tests in test_bigfix_client.py (0 skipped)

affects:
  - 02-04: AxoniousParser (parallel — no shared-file conflict, minimal __init__.py not colliding)
  - 02-05: StagingManager receives BigFixClient.fetch() output (list[dict] with computer_id, user_name)
  - 02-06: Finalizes __init__.py __all__ with all four module exports

tech-stack:
  added: []
  patterns:
    - "HTTP Basic Auth via requests.Session: session.auth = (username, api_token); session.verify = ssl_verify"
    - "BESAPI XML parse: ET.fromstring + findall('.//Tuple') + arity guard len(answers) != 2"
    - "Manual retry loop: for attempt in range(3), catch Timeout/ConnectionError/HTTPError, 4xx raises immediately (Pitfall 7)"
    - "Token security: api_token only ever stored in session.auth tuple; never in any instance attribute or log ctx dict"
    - "SSL downgrade warning: urllib3.disable_warnings + logger.warning at __init__ when ssl_verify=False"

key-files:
  created:
    - src/bigfix_rolesync/ingest/__init__.py
    - src/bigfix_rolesync/ingest/bigfix_client.py
  modified:
    - tests/test_bigfix_client.py

key-decisions:
  - "ingest/__init__.py exports BigFixClient now (deviation from pure minimal marker) so test_bigfix_client.py import works; 02-06 adds remaining exports"
  - "RELEVANCE_EXPR stored as module-level string constant, split across string literals to preserve verbatim content while fitting line length"
  - "9 tests implemented (3 additional beyond plan's 6 required): test_4xx_not_retried, test_ssl_verify_true_by_default, test_ssl_verify_false_logs_warning"
  - "PYTHONPATH workaround documented: parallel worktrees share user-level site-packages; tests run with explicit PYTHONPATH when editable install races"

requirements-completed: [FUN-01.1, FUN-01.2, NFR-02, NFR-03]

duration: 7min
completed: 2026-06-14T16:09:48Z
---

# Phase 2 Plan 03: BigFixClient Implementation Summary

**BigFixClient: HTTP Basic Auth (D-02), single POST to /api/query with verbatim D-04 relevance (D-03), BESAPI XML tuple parsing (D-01), Wagga filtering (D-05), 3-attempt exponential backoff retry (D-08), ssl_verify warning (D-06) — token never logged (NFR-03.1)**

## Performance

- **Duration:** ~7 min
- **Started:** 2026-06-14T16:03:13Z
- **Completed:** 2026-06-14T16:09:48Z
- **Tasks:** 2
- **Files modified:** 3 (2 created + 1 modified)

## Accomplishments

- Created `src/bigfix_rolesync/ingest/__init__.py` — minimal package marker with BigFixClient re-export so test_bigfix_client.py import resolves (plan NOTE: full __all__ finalized in 02-06)
- Created `src/bigfix_rolesync/ingest/bigfix_client.py` — BigFixClient class, 275 lines, implementing all D-01 through D-08 decisions and NFR-03.1 token-security requirement
- Implemented `RELEVANCE_EXPR` module-level constant with verbatim D-04 expression (contains `bes property "user name"` — acceptance criterion confirmed)
- Modified `tests/test_bigfix_client.py` — removed all 6 `@pytest.mark.skip` markers, implemented 9 tests (6 required + 3 additional for 4xx non-retry, SSL default, SSL warning behaviors)
- All 9 tests pass; 0 tests skipped; patches dotted path `bigfix_rolesync.ingest.bigfix_client.requests.Session` correctly

## Task Commits

| Task | Name | Commit | Type |
|------|------|--------|------|
| 1 GREEN | Create ingest package marker and BigFixClient | `baee15e` | feat |
| 2 GREEN | Implement BigFixClient test suite (9 tests) | `a3bad55` | feat |

## TDD Gate Compliance

This plan's stubs were the RED gate (written in 02-01). Wave 3 executes GREEN:
- GREEN gate: `baee15e` — feat(02-03) BigFixClient implementation; tests transitioned from importorskip-skip to 9 collected + passing
- GREEN gate: `a3bad55` — feat(02-03) test implementations; 9/9 pass, 0 skipped
- REFACTOR: No cleanup needed — implementation is clean and well-structured

## Files Created/Modified

- `src/bigfix_rolesync/ingest/__init__.py` — Package marker + BigFixClient re-export (5 lines; full __all__ in 02-06)
- `src/bigfix_rolesync/ingest/bigfix_client.py` — BigFixClient class (275 lines):
  - `RELEVANCE_EXPR` verbatim D-04 constant
  - `__init__`: session.auth, session.verify, ssl_verify WARNING, token never stored separately
  - `fetch()`: snapshot_date → `_with_retry(_post_query)` → `_parse_besapi()`
  - `_post_query()`: POST to `/api/query` with form-data `{"relevance": RELEVANCE_EXPR}`
  - `_with_retry()`: 3 attempts, 1s/2s backoff, Timeout/ConnectionError/5xx retried, 4xx raises immediately
  - `_parse_besapi()`: ET.fromstring, findall('.//Tuple'), arity guard, Wagga filter ×2, zero-record WARNING
- `tests/test_bigfix_client.py` — 9 tests, 4 test classes:
  - `TestBigFixClientAuth`: test_auth_header, test_token_not_logged
  - `TestBigFixClientFetch`: test_fetch_parses_tuples, test_wagga_filtered
  - `TestBigFixClientRetry`: test_retry_on_503, test_max_retries_raises, test_4xx_not_retried
  - `TestBigFixClientSecurity`: test_ssl_verify_true_by_default, test_ssl_verify_false_logs_warning

## Decisions Made

- **ingest/__init__.py exports BigFixClient immediately:** The Wave 0 test stub (`test_bigfix_client.py`) was written with `from bigfix_rolesync.ingest import BigFixClient`. To avoid modifying the stub import, `__init__.py` was given a BigFixClient re-export rather than staying truly empty. The plan's NOTE "minimal package marker" was interpreted as "no full __all__ yet" — but one export was required for the test to collect. Plan 02-06 finalizes the full `__all__`.
- **9 tests instead of 6:** Added `test_4xx_not_retried` (Pitfall 7 coverage), `test_ssl_verify_true_by_default` (D-06 default assertion), `test_ssl_verify_false_logs_warning` (T-02-03b logging check). All additional tests address STRIDE threat model mitigations.
- **PYTHONPATH workaround:** When parallel worktrees share a user-level site-packages directory, editable installs race. Tests must be run as: `PYTHONPATH=src python -m pytest tests/test_bigfix_client.py`. The orchestrator should note this before the wave merge.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] ingest/__init__.py must export BigFixClient**
- **Found during:** Task 2 (running tests after Task 1 commit)
- **Issue:** `test_bigfix_client.py` was written in 02-01 with `from bigfix_rolesync.ingest import BigFixClient`. The plan asked for a "minimal package marker" with no exports, which caused `ImportError` on collection.
- **Fix:** Added `from bigfix_rolesync.ingest.bigfix_client import BigFixClient` + `__all__ = ["BigFixClient"]` to `__init__.py`. This is consistent with the plan's intent; the "no __all__" restriction referred to avoiding premature exports of modules not yet implemented (02-04 modules).
- **Files modified:** `src/bigfix_rolesync/ingest/__init__.py`
- **Commit:** `baee15e`

## Known Stubs

None — BigFixClient is fully implemented and all tests pass.

## Threat Surface Scan

All four STRIDE threats from the plan's `<threat_model>` are mitigated:

| Threat ID | Category | Mitigation Status |
|-----------|----------|-------------------|
| T-02-03a | Information Disclosure (token logging) | Mitigated: api_token only stored in `session.auth` tuple, never in instance attribute or log ctx. `test_token_not_logged` asserts no token in any log record at DEBUG level. |
| T-02-03b | Spoofing (TLS downgrade) | Mitigated: ssl_verify defaults True; `test_ssl_verify_false_logs_warning` confirms WARNING emitted at construction when ssl_verify=False. `urllib3.disable_warnings` suppresses the urllib3 noise. |
| T-02-03c | Tampering (BESAPI XML) | Mitigated: ET does not execute external entities; arity guard (len(answers) != 2) skips malformed tuples; BigFix is trusted internal system. |
| T-02-03d | DoS (retry loop) | Mitigated: Only Timeout/ConnectionError/5xx retried; `test_4xx_not_retried` confirms 4xx raises immediately (Pitfall 7); max 3 attempts, backoff capped at 60s. |

No new network endpoints, auth paths, or schema changes introduced beyond what the plan's threat model anticipated.

---
*Phase: 02-data-ingestion*
*Completed: 2026-06-14*

## Self-Check: PASSED

Files verified:
- FOUND: src/bigfix_rolesync/ingest/__init__.py
- FOUND: src/bigfix_rolesync/ingest/bigfix_client.py
- FOUND: tests/test_bigfix_client.py
- FOUND: .planning/phases/02-data-ingestion/02-03-SUMMARY.md

Commits verified:
- FOUND: baee15e (Task 1 - ingest package + BigFixClient)
- FOUND: a3bad55 (Task 2 - test suite implementation)
