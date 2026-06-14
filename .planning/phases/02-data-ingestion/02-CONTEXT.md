# Phase 2: Data Ingestion - Context

**Gathered:** 2026-06-14
**Status:** Ready for planning

<domain>
## Phase Boundary

Build two data ingestion pipelines — BigFix REST API client and Axonious CSV parser — that populate DuckDB in-memory staging tables, perform user identity matching, and expose a clean interface for the Phase 3 role engine to query.

This phase does NOT do role matching, change detection, or API dispatch. It stops at: data in DuckDB staging tables, identities resolved, unmatched users recorded.

</domain>

<decisions>
## Implementation Decisions

### BigFix API Client (D-01 through D-06)
- **D-01:** Response format is **BESAPI XML** — parse with `xml.etree.ElementTree` (stdlib, no extra deps)
- **D-02:** Auth is **HTTP Basic Auth** — `requests.Session(auth=(username, api_token))`. Credentials sent on every request. No `/api/login` step needed. The session is used for connection pooling and auth persistence, not cookie-based session management. Account type: dedicated Windows service account (e.g., `svc_bigfix_rolesync`), plain name format (no `DOMAIN\` prefix), Windows account password as the token.
- **D-03:** Query endpoint is **`/api/query`** (custom relevance) — single POST call returns all computers + users in one response
- **D-04:** Relevance expression to use (provided by user, verbatim):
  ```
  ((  item 0 of it as string , item 1 of it    ) of  (((id of item 0 of it),  (if (exists result (item 0 of it, item 1 of it) and  exists values of result (item 0 of it, item 1 of it) ) then concatenation "|" of ( values of result (item 0 of it, item 1 of it) ) else ("Wagga") ) ) of (elements of intersection of ((sets of items 0 of (computers of it, values whose (not(it as lowercase = "<none>") ) of it) of results of bes property  "user name")),  bes property "user name" )))
  ```
  Returns `(computer_id, pipe-separated-usernames)` pairs. **Username is plain format** (e.g. `jfannon`) — NO `DOMAIN\` prefix.
- **D-05:** The placeholder `"Wagga"` means no users logged on — filter it out before processing
- **D-06:** SSL verification is **configurable** — `ssl_verify: true` by default in config.json; operators with self-signed certs set `ssl_verify: false`

### HTTP Client (D-07 through D-08)
- **D-07:** Use **`requests`** as an explicit runtime dependency (add to `[project.dependencies]` in pyproject.toml, not just dev deps). Session HTTP Basic Auth flow is much cleaner with `requests.Session()`
- **D-08:** Retry logic is a **manual retry loop** in `BigFixClient` — `for attempt in range(max_attempts)` with `time.sleep(backoff_delay)`. Exponential backoff: 1s, 2s, 4s, 8s (max 60s), 3 attempts max. Log each retry at WARNING level with attempt number and delay. Easier to unit-test and log than urllib3.Retry adapter.

### Configuration Fields (D-09, D-15)
- **D-09 (renumbered from D-15):** Three new fields added to `ConfigLoader._REQUIRED_FIELDS`:
  - `axonious_csv_path` — path to daily Axonious CSV; must exist and be readable at startup (fail-fast)
  - `ssl_verify` — boolean; default `true`
  - `bigfix_api_username` — plain Windows account name of the BigFix service account (e.g., `svc_bigfix_rolesync`); **config.json only** (no env var override, not in `_SENSITIVE_FIELDS`)
  - `bigfix_api_token` — Windows account password for the service account; already in `_REQUIRED_FIELDS` and `_SENSITIVE_FIELDS`

### Identity Matching (D-10 through D-13)
- **D-10:** Match BigFix plain `Username` against Axonious using **three strategies in priority order** (first positive match wins):
  1. `userId` column in Axonious (direct match)
  2. Email prefix — strip `@domain` from `email` column
  3. Entra ID prefix — strip `@domain` from `entraid` column
- **D-11:** Matching is **case-sensitive** — preserve original casing from both sources. Do not lowercase either side.
- **D-12:** `"Wagga"` placeholder from BigFix is filtered out **before** the matching step — never attempt to match it as a username
- **D-13:** When no match is found across all three strategies, persist the unmatched pair to `stg_unmatched` DuckDB table for reporting (computer_id, bigfix_username, reason). Do NOT log at WARNING for every miss — service accounts and admin accounts not in Axonious are expected and numerous.

### DuckDB Lifecycle (D-14 through D-16)
- **D-14:** DuckDB is **in-memory** — `duckdb.connect(':memory:')`. Created fresh on every pipeline run. No disk artifact to clean up between runs.
- **D-15:** Three staging tables created in DuckDB:
  - `stg_bigfix_computers`: `(computer_id VARCHAR, computer_name VARCHAR, user_name VARCHAR, snapshot_date DATE)`
  - `stg_axonious_users`: `(email VARCHAR, firstName VARCHAR, lastName VARCHAR, title VARCHAR, department VARCHAR, adGroups VARCHAR, userId VARCHAR, entraid VARCHAR)` — plus any additional columns from the CSV preserved as-is
  - `stg_unmatched`: `(computer_id VARCHAR, bigfix_username VARCHAR, reason VARCHAR, snapshot_date DATE)`
- **D-16:** A single `duckdb.connect(':memory:')` is created once in `handle_run()` and passed to all components. Each component that calls `duckdb.connect(':memory:')` independently gets a separate, isolated database — this is the critical anti-pattern to avoid.

### Axonious CSV Parser (D-17 through D-19)
- **D-17:** Parse with `csv.DictReader` (stdlib). `adGroups` field is pipe-delimited (`|`) — split into a Python list for downstream use but store as the raw pipe-delimited string in DuckDB
- **D-18:** Required fields for a valid row: `email` AND `title` (per FUN-01.4). Missing either → skip row with WARNING log including row number and which fields are missing
- **D-19:** Normalize: trim whitespace from all string fields. Do NOT lowercase — preserve case from Axonious (matching is case-sensitive per D-11)

### Pipeline Reporting (D-20)
- **D-20:** At ingestion completion, log a **single structured JSON INFO entry** in `execution.log`:
  ```json
  {"event": "ingestion_complete", "bigfix_rows": N, "axonious_rows": N, "matched": N, "unmatched": N, "elapsed_sec": N.N}
  ```
  Unmatched count is logged at **INFO level** — service accounts not in Axonious are expected and not an error condition. No WARNING threshold. Consistent with Phase 1 D-02 JSON log format.

### Claude's Discretion
- Staging table column ordering and exact SQL DDL (within the schema defined in D-15)
- Whether to use `duckdb.connect()` as a context manager or hold it open for the pipeline lifetime
- File layout: new modules under `src/bigfix_rolesync/ingest/bigfix_client.py`, `src/bigfix_rolesync/ingest/axonious_parser.py`, `src/bigfix_rolesync/ingest/staging.py` (or similar)
- Whether `BigFixClient` stores the session in the instance or re-authenticates per call

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project Context
- `.planning/REQUIREMENTS.md` §FUN-01 — Full data ingestion requirements (FUN-01.1 through FUN-01.5)
- `.planning/REQUIREMENTS.md` §NFR-01, §NFR-02 — Performance (< 10 min end-to-end) and reliability (retry, partial failure) requirements
- `.planning/PROJECT.md` — Tech stack, architecture diagram, BigFix REST API integration pattern
- `.planning/ROADMAP.md` §Phase 2 — Phase deliverables and success criteria

### Phase 1 Codebase (what Phase 2 builds on)
- `src/bigfix_rolesync/config/loader.py` — `ConfigLoader` class; Phase 2 adds `axonious_csv_path`, `ssl_verify`, and `bigfix_api_username` to `_REQUIRED_FIELDS`
- `src/bigfix_rolesync/db/connection.py` — `open_connection()`, `get_connection()` patterns to follow for DuckDB factory
- `src/bigfix_rolesync/logging/setup.py` — `LoggerFactory.get_logger('module_name')` — all Phase 2 modules MUST use this
- `src/bigfix_rolesync/audit/audit_logger.py` — `AuditLogger.log_role_change()` pattern for dual-write events
- `.planning/phases/01-foundation/01-CONTEXT.md` — Phase 1 decisions (D-01 through D-11) that constrain Phase 2

### BigFix API
- No external spec available — BigFix REST API docs are behind BigFix HCL portal. Use the relevance expression in D-04 verbatim. Parse BESAPI XML with `xml.etree.ElementTree`. Auth: HTTP Basic Auth per D-02.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `ConfigLoader` (`config/loader.py`) — ready to use; add `axonious_csv_path`, `ssl_verify`, and `bigfix_api_username` to `_REQUIRED_FIELDS`; `bigfix_api_token` already in `_SENSITIVE_FIELDS`
- `LoggerFactory.get_logger('ingest.bigfix')`, `get_logger('ingest.axonious')` — standard logger pattern
- `open_connection()` context manager (`db/connection.py`) — follow this pattern for a DuckDB connection factory
- `AuditLogger` (`audit/audit_logger.py`) — available for logging ingestion summary events

### Established Patterns
- **Fail-fast validation**: collect all errors in a list, raise a single exception (ConfigError pattern)
- **Stdlib-only for non-network code**: CSV parsing, XML parsing, file I/O — keep using stdlib
- **Module layout**: one module per concern, `__init__.py` with `__all__` exports, test file mirrors source file name
- **Context manager for resources**: `with open_connection() as conn` — follow same pattern for DuckDB
- **JSON structured logging**: Phase 1 D-02 format — all structured log entries use `{"ts": "...", "level": "...", "module": "...", "msg": "...", "ctx": {...}}`

### Integration Points
- `__main__.py` `handle_run()` is the Phase 2 entry point — currently a stub that Phase 2 replaces with: `BigFixClient.fetch()` → `AxoniousParser.parse()` → `StagingManager.load()` → `IdentityMatcher.match()` → log `ingestion_complete` summary
- `ConfigLoader._REQUIRED_FIELDS` — needs `axonious_csv_path`, `ssl_verify`, and `bigfix_api_username` added
- `config/config.template.json` — needs `axonious_csv_path`, `ssl_verify`, and `bigfix_api_username` fields added

</code_context>

<specifics>
## Specific Ideas

- **Relevance expression is provided verbatim** (D-04) — do not simplify or modify it. Use it exactly as given.
- **`"Wagga"` is the BigFix null-user placeholder** — not a real username. Filter before any identity matching.
- **Username format from BigFix is plain** (e.g. `jfannon`) — NO domain prefix. Same plain format is expected in Axonious.
- **Three-way identity match** (userId → email prefix → entraid prefix) — try in order, use first hit. Case-sensitive.
- **Single DuckDB connection**: Create one `duckdb.connect(':memory:')` in `handle_run()` and pass it to `StagingManager`, `IdentityMatcher` — do NOT let individual components create their own connections.
- **Service account credentials**: `bigfix_api_username` is the plain Windows account name (e.g., `svc_bigfix_rolesync`); `bigfix_api_token` is the Windows account password. Both required in config.json.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 2-Data Ingestion*
*Context gathered: 2026-06-14*
