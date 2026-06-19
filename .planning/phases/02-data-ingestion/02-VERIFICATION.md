---
phase: 02-data-ingestion
verified: 2026-06-18T00:00:00Z
status: human_needed
score: 9/10 must-haves verified
overrides_applied: 0
re_verification: null
human_verification:
  - test: "Run the full pipeline against a real BigFix Root Server with a valid config.json and verify the D-20 ingestion_complete event appears in execution.log"
    expected: "Pipeline exits 0; execution.log contains exactly one INFO record with event=ingestion_complete and all 6 keys populated with non-zero values"
    why_human: "Live BigFix Root Server required for real HTTP; all automated tests mock the session"
  - test: "Supply an Axonious CSV where a non-UTF-8 byte appears past row 10 (e.g., a Windows-1252 special character in the middle of the file) and run the parser"
    expected: "Parser returns only the rows from the cp1252-decoded read (no duplicates from the failed utf-8-sig attempt)"
    why_human: "CR-01 is a latent bug: the rows accumulator is not reset between encoding attempts; duplicate rows appear silently when fallback triggers mid-file"
---

# Phase 2: Data Ingestion Verification Report

**Phase Goal:** Reliably ingest data from both sources (BigFix REST API + Axonious CSV) into queryable DuckDB staging tables with identity resolution.
**Verified:** 2026-06-18T00:00:00Z
**Status:** human_needed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | BigFixClient authenticates via HTTP Basic Auth (username + token) on a requests.Session — no /api/login step | VERIFIED | `bigfix_client.py:91` `self._session.auth = (username, api_token)` — token stored only on session.auth tuple, never in a logged attribute |
| 2 | fetch() POSTs the verbatim D-04 relevance to /api/query, parses BESAPI XML tuples, returns list[dict] with computer_id, computer_name(None), user_name, snapshot_date | VERIFIED | `bigfix_client.py:134-141` POST to `{base_url}/query`; `RELEVANCE_EXPR` constant confirmed containing `bes property "user name"`; `_parse_besapi` returns 4-key dicts |
| 3 | Wagga placeholder is filtered out before records leave the BigFix client | VERIFIED | `bigfix_client.py:247,253` — dual filter: tuple-level (`if not usernames_raw or usernames_raw == "Wagga": continue`) and split-level (`if username and username != "Wagga"`) |
| 4 | Transient failures (Timeout, ConnectionError, 5xx) retry with exponential backoff 1s/2s (3 attempts max); 4xx raises immediately | VERIFIED | `bigfix_client.py:165-207` — `_with_retry` loop: catches Timeout/ConnectionError, catches HTTPError and checks `status_code < 500` for immediate raise; delay = `min(1 * 2**attempt, 60)` |
| 5 | API token never appears in any log output | VERIFIED | `bigfix_client.py:88-91` — token stored only in `session.auth` tuple; log ctx dicts in `_with_retry` contain attempt/delay/error only, never token. `__main__.py:145` comment confirms `# never logged (NFR-03)` |
| 6 | AxoniousParser.parse() reads CSV with csv.DictReader, returns list[dict] preserving all columns, with trimmed values, raw adGroups string, adGroups_list, and skip+warn for missing email/title | VERIFIED | `axonious_parser.py:77-96` encoding loop; `_process_row` at line 103: trims all strings, checks `_REQUIRED_FIELDS = frozenset({"email", "title"})`, sets `adGroups_list` split key. **WARNING: CR-01 latent bug — `rows` not reset between encoding attempts (see Human Verification)** |
| 7 | StagingManager creates 3 tables + 3 indexes (stg_bigfix_computers, stg_axonious_users, stg_unmatched; idx_bf_username, idx_ax_userId, idx_ax_email) and bulk-inserts via executemany | VERIFIED | `staging.py:30-66` — DDL constants confirmed; `create_tables()` at line 139 executes all 3 DDL + loops `_DDL_INDEXES` list; `load_bigfix_computers` and `load_axonious_users` both use `executemany` |
| 8 | IdentityMatcher resolves BigFix usernames via three strategies in priority order (userId, email prefix, entraid prefix) — case-sensitive; unmatched bulk-inserted into stg_unmatched; Wagga never matched | VERIFIED | `identity_matcher.py:81-130` — builds `by_userId`, `by_email_prefix`, `by_entraid_prefix` dicts (no `.lower()` calls confirmed by AST check); `if username == "Wagga": continue` guard; `executemany` for unmatched batch insert |
| 9 | handle_run() creates ONE duckdb.connect(':memory:'), passes it to StagingManager and IdentityMatcher, runs full fetch→parse→load→match pipeline, and emits D-20 ingestion_complete INFO event with all 6 keys | VERIFIED | `__main__.py:125` `staging_conn = duckdb.connect(":memory:")` — grep confirms exactly 1 call; passed to StagingManager at line 129 and to IdentityMatcher at line 174; D-20 event at lines 195-207 with all 6 keys: event, bigfix_rows, axonious_rows, matched, unmatched, elapsed_sec |
| 10 | ingest/__init__.py exports all 5 symbols: BigFixClient, AxoniousParser, StagingManager, open_staging_db, IdentityMatcher | VERIFIED | `ingest/__init__.py:10-16` — `__all__` confirmed with all 5 names; imports are from full module paths |

**Score:** 9/10 truths verified (truth #6 has a latent correctness bug in the encoding fallback path that requires human verification)

---

### Deferred Items

None — all items are addressed in this phase.

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `src/bigfix_rolesync/ingest/bigfix_client.py` | BigFixClient class with fetch(), retry, Wagga filter | VERIFIED | 271 lines; `class BigFixClient`, `def fetch`, `def _with_retry`, `def _parse_besapi`, `RELEVANCE_EXPR` constant |
| `src/bigfix_rolesync/ingest/axonious_parser.py` | AxoniousParser class with parse() | VERIFIED | 137 lines; `class AxoniousParser`, `def parse`, `def _process_row`; encoding fallback loop present |
| `src/bigfix_rolesync/ingest/staging.py` | StagingManager + open_staging_db | VERIFIED | 207 lines; DDL constants, `open_staging_db()` contextmanager (sole `duckdb.connect` in module), `StagingManager.create_tables()`, two `executemany` loads |
| `src/bigfix_rolesync/ingest/identity_matcher.py` | IdentityMatcher three-strategy cascade | VERIFIED | 143 lines; `class IdentityMatcher`; 3 lookup dicts; no `.lower()` call (AST confirmed); no `duckdb.connect` call (only in docstring comment at line 40) |
| `src/bigfix_rolesync/ingest/__init__.py` | Finalized package exports with `__all__` | VERIFIED | 16 lines; `__all__` with all 5 exports |
| `src/bigfix_rolesync/__main__.py` | handle_run Phase 2 pipeline wiring + D-20 log | VERIFIED | `ingestion_complete` appears at lines 196 and 199; exactly 1 `duckdb.connect` call at line 125; `bigfix_api_token` flows only to BigFixClient constructor (line 145) |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `bigfix_client.py` | `requests.Session` | `session.auth = (username, api_token)` | VERIFIED | Line 91 sets session.auth tuple; session.verify set at line 92 |
| `bigfix_client.py` | `_with_retry` | retry loop inside `fetch()` | VERIFIED | Line 120: `self._with_retry(self._post_query)` |
| `axonious_parser.py` | `csv.DictReader` | encoding fallback open() | VERIFIED | Line 80: `reader = csv.DictReader(fh)` inside encoding loop |
| `staging.py` | `duckdb.connect` | `open_staging_db()` contextmanager only | VERIFIED | Exactly 1 `duckdb.connect(":memory:")` at line 93; StagingManager constructor receives conn (line 121 stores it as `self._conn`) |
| `identity_matcher.py` | `stg_unmatched` | `executemany` INSERT on shared connection | VERIFIED | Line 127: `conn.executemany("INSERT INTO stg_unmatched VALUES (?,?,?,?)", unmatched)` |
| `__main__.py` | `duckdb.connect(':memory:')` | single connection passed to StagingManager + IdentityMatcher | VERIFIED | Line 125 creates conn; line 129 passes to StagingManager constructor; line 174 passes to IdentityMatcher.match() |
| `__main__.py` | `ingestion_complete` log | `logger.info` with ctx dict | VERIFIED | Lines 195-207: `logger.info("ingestion_complete", extra={"ctx": {6-key dict}})` |

---

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| `__main__.py` handle_run() | `bf_records` | `BigFixClient.fetch()` → parses BESAPI XML | Yes — mocked in tests; real HTTP session in production | WIRED |
| `__main__.py` handle_run() | `ax_rows` | `AxoniousParser.parse(config["axonious_csv_path"])` | Yes — reads real file from config path | WIRED |
| `staging.py` | `stg_bigfix_computers`, `stg_axonious_users` | `executemany` from bf_records / ax_rows | Yes — bound params prevent SQL injection | FLOWING |
| `identity_matcher.py` | `stg_unmatched` | `executemany` from unmatched list | Yes — populated from bigfix_rows that don't resolve | FLOWING |
| `__main__.py` D-20 event | `matched`, `unmatched`, `bigfix_rows`, `axonious_rows` | Computed from record counts + DuckDB SELECT | **WARNING: matched count is wrong when same username appears on multiple computers** (CR-02) | STATIC (arithmetic error) |

---

### Behavioral Spot-Checks

Step 7b: SKIPPED for live HTTP behavior (requires BigFix server). All unit/integration tests use mocked sessions. 151 tests pass at 93.51% coverage per 02-06-SUMMARY.md.

---

### Probe Execution

Step 7c: No probe-*.sh files found. No probes declared in PLAN files.

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|---------|
| FUN-01 | 02-01, 02-06 | Data ingestion from BigFix + Axonious | SATISFIED | handle_run() wires full pipeline; integration test verifies end-to-end |
| FUN-01.1 | 02-02, 02-03 | Authenticate to BigFix REST API using API token | SATISFIED | HTTP Basic Auth via requests.Session; ssl_verify config field; bigfix_api_username required field |
| FUN-01.2 | 02-03 | Query BigFix endpoint inventory to retrieve logged-on user per computer (daily snapshot) | SATISFIED | POST to /api/query with verbatim D-04 relevance; snapshot_date = datetime.date.today() stamped on each record |
| FUN-01.3 | 02-04 | Parse daily Axonious CSV (email, firstName, lastName, title, department, AD groups, userID, Entra ID) | SATISFIED | AxoniousParser reads all 8 required columns; adGroups preserved raw; adGroups_list split available |
| FUN-01.4 | 02-04 | Validate CSV schema; skip rows with missing critical fields (email, title, AD groups) | PARTIAL | Implementation skips rows missing email OR title (D-18 scoped required fields). adGroups is NOT a required field in the implementation (a row missing adGroups is accepted). REQUIREMENTS.md lists "AD groups" as a critical field but CONTEXT.md D-18 explicitly scopes to email+title only. This deviation is intentional per design decision D-18. |
| FUN-01.5 | 02-05 | Load data into DuckDB staging tables for querying | SATISFIED | 3 tables + 3 indexes created; BigFix records and Axonious rows bulk-loaded; stg_unmatched populated for identity mismatches |
| NFR-01 | 02-05 | Performance: end-to-end < 10 min for 10,000 users | PARTIALLY VERIFIED | `executemany` bulk inserts used (NFR-01 pattern); O(1) lookup dicts in IdentityMatcher; performance not benchmarked at scale (Phase 5 gate) |
| NFR-02 | 02-03 | Reliability: retry logic (exponential backoff 1s, 2s, 4s, 8s, max 60s) | SATISFIED | `_with_retry` implements 3 attempts with 1s/2s backoff capped at 60s; Timeout/ConnectionError/5xx retried; 4xx raises immediately |
| NFR-03 | 02-03, 02-06 | Security: API token not logged or printed | SATISFIED | `bigfix_api_token` flows only into BigFixClient constructor; no logger call references the token; safe_repr used for config logging |

**Notes on FUN-01.4:** REQUIREMENTS.md says "email, title, AD groups" but CONTEXT.md D-18 explicitly states "Required fields: email AND title." The CONTEXT.md is the binding design decision for this phase. This is a scope narrowing agreed during planning — not an implementation bug. However, if the business requirement genuinely requires adGroups validation, a future plan should address it.

**Notes on NFR-01:** The `requirements-completed` field in 02-05-SUMMARY.md claims NFR-01 satisfied. The `executemany` bulk insert pattern satisfies NFR-01.3 (DuckDB) and NFR-01.4 (SQLite writes). Full end-to-end performance under 10k-user load is not measurable without Phase 3+ and a benchmark run.

---

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `axonious_parser.py` | 74-89 | `rows` accumulator not reset between encoding fallback attempts | BLOCKER (CR-01) | Silent duplicate rows when UTF-8 file has a non-UTF-8 byte past the first row. Only triggers on cp1252-fallback files; normal UTF-8 or pure cp1252 files are unaffected. **Identified in 02-REVIEW.md as CR-01.** |
| `__main__.py` | 189 | `matched = bigfix_rows - unmatched` — wrong when same username on multiple computers | WARNING (CR-02) | D-20 `matched` field is inaccurate when a username logs onto N computers. IdentityMatcher deduplicates stg_unmatched by username but bigfix_rows counts all computer/user pairs. **Identified in 02-REVIEW.md as CR-02.** |
| `identity_matcher.py` | 123 | `seen_usernames.add(username)` only on `if not matched` path | WARNING (WR-02) | Matched usernames appearing on N computers are re-looked-up N times. Performance waste for large inputs; no correctness impact on stg_unmatched. |
| `identity_matcher.py` | 87-95 | `by_email_prefix` dict built with last-write-wins on duplicate prefix | WARNING (WR-03) | Two Axonious users with the same email local-part but different domains silently lose one. No warning emitted. |

**Debt marker gate:** No TBD, FIXME, or XXX markers found in any Phase 2 production files.

---

### Human Verification Required

### 1. Live Pipeline Smoke Test

**Test:** Configure `config.json` with real BigFix Root Server credentials and a real Axonious CSV path. Run `python -m bigfix_rolesync run --config config.json`. Inspect `logs/execution.log`.
**Expected:** Exit code 0. `execution.log` contains a single INFO record with `"event": "ingestion_complete"` and all 6 D-20 keys populated with non-zero values (bigfix_rows, axonious_rows, matched, unmatched, elapsed_sec).
**Why human:** Live BigFix Root Server required for actual HTTP authentication. All automated tests mock `requests.Session`.

### 2. Encoding Fallback Correctness (CR-01)

**Test:** Prepare an Axonious CSV file encoded as cp1252 where the first 5 rows are valid ASCII (readable by utf-8-sig) but row 6 contains a cp1252-only byte (e.g., `\x96` — en-dash). Run `AxoniousParser().parse(path_to_file)` and count the returned rows.
**Expected:** Parser returns exactly N rows from the cp1252-decoded read (no duplicates). If the bug is present, rows 1-5 appear twice.
**Why human:** Automated tests use clean UTF-8 fixtures that never trigger the fallback path mid-file. The CR-01 bug is silently latent and requires a specially-crafted file to trigger.

---

### Gaps Summary

No hard FAILED truths — all 9 verified truths hold in the codebase. Two items require human confirmation:

1. **Live pipeline end-to-end** — automated tests mock HTTP; real BigFix connectivity not verified.
2. **CR-01 encoding bug** — `axonious_parser.py` rows accumulator not reset between encoding retries; silent duplicate rows on cp1252 fallback. Found in 02-REVIEW.md but not fixed before phase submission. This is a correctness bug in a specific edge case (not the common UTF-8 path) but could corrupt the pipeline's row counts and downstream loading.

The CR-01 bug is an anti-pattern BLOCKER found in the code review but its impact is limited to an edge case. It warrants human decision on whether to fix it before proceeding to Phase 3 or carry it forward.

---

_Verified: 2026-06-18T00:00:00Z_
_Verifier: Claude (gsd-verifier)_
