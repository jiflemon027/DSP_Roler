---
version: 1.0.0
status: ACTIVE
last_updated: 2026-06-09
---

# BigFix-RoleSync Roadmap

## Overview

5-phase delivery plan spanning 5 weeks. Each phase produces a gate-passing increment with verified deliverables.

| Phase | Name | Goal | Duration | Deliverable |
|-------|------|------|----------|-------------|
| **1** | **Foundation** | Project scaffold, SQLite schema, audit infrastructure | 1 week | CLI tool + DB schema + logging |
| **2** | **Data Ingestion** | BigFix REST API client + Axonious CSV parser | 1 week | Staging tables in DuckDB + tests |
| **3** | **Role Engine** | Role rule evaluation + user eligibility matching | 1 week | Results table populated + role matching logic |
| **4** | **Delta & Dispatch** | Change detection + BigFix task dispatch | 1 week | End-to-end automation + API integration |
| **5** | **Testing & Deploy** | Integration tests, performance validation, deployment | 1 week | Production-ready package + ops docs |

**MVP Gate:** Phase 3 (read-only: ingest + match Ã¢ÂÂ results table, no dispatch yet)  
**GA Gate:** Phase 5 (full automation: detection + dispatch + audit)

---

## Phase 1: Foundation

**Scope:** Project scaffold, SQLite schema, audit infrastructure, CLI framework  
**Duration:** 1 week  
**Goal:** Enable Phases 2-5 with robust, auditable infrastructure

### Deliverables

1. **Project Structure**
   - Python project scaffold (pyproject.toml, setup.py)
   - Directory layout: `src/`, `tests/`, `config/`, `logs/`, `data/`
   - Virtual environment setup (Python 3.11+)

2. **SQLite Database Schema**
   - `role_definitions` table (role_id PK, role_name, description, priority, active_flag, created_at, updated_by)
   - `role_rules` table (rule_id PK, role_id FK, condition_type, condition_value, operator, priority, active_flag)
   - `results` table (user_name, computer_id, assigned_role, first_seen, last_seen, change_type, audit_ts)
   - `audit_log` table (id PK, timestamp, user_name, computer_id, old_role, new_role, source_attrs, task_id, status, details)
   - Indexes on user_name, computer_id, role_id, timestamp for query performance

3. **Audit & Logging Infrastructure**
   - Logger module with file rotation (execution.log, audit.log, error.log, daily rotation)
   - Structured logging format (JSON-friendly for parsing): timestamp, level, module, message, context
   - SQLite audit table for queryable role change history
   - Dry-run mode that logs changes without modifying DB or calling APIs

4. **Configuration Management**
   - `config.json` template (BigFix API endpoint, auth token, Axonious CSV path, SQLite DB path, logging level, schedule)
   - Config validation on startup (required fields, type checking, file permissions)
   - Environment variable override capability for sensitive fields (BIGFIX_TOKEN, etc.)

5. **CLI Framework**
   - Entrypoint script: `bigfix-rolesync [run|validate|reset-db|export-audit]`
   - `run` Ã¢ÂÂ execute full pipeline (ingest Ã¢ÂÂ match Ã¢ÂÂ detect Ã¢ÂÂ dispatch)
   - `validate` Ã¢ÂÂ check config, DB schema, BigFix connectivity, Axonious CSV format
   - `reset-db` Ã¢ÂÂ clear results/audit tables (for testing)
   - `export-audit` Ã¢ÂÂ dump audit log to CSV for external reporting

6. **Tests**
   - Unit tests: config parsing, logger setup, DB schema validation
   - Integration test: validate DB creation, table creation, audit logging
   - Test fixtures: mock config, sample Axonious CSV, mock BigFix responses

### Success Criteria

- [x] Project builds and runs `bigfix-rolesync --help` without errors
- [x] SQLite schema is created on first run; all tables present with correct columns
- [x] Logs are written to files with expected format; rotation works daily
- [x] Config validation catches missing/invalid fields and provides helpful error messages
- [x] All unit + integration tests pass (>90% coverage for Phase 1 code)

### Requirements Coverage

- FUN-02 (role definition storage)
- FUN-06 (audit logging)
- NFR-04 (self-contained, operational)
- NFR-05 (maintainability, tests)

---

## Phase 2: Data Ingestion

**Scope:** BigFix REST API client + Axonious CSV parser + DuckDB staging  
**Duration:** 1 week  
**Goal:** Reliably ingest data from both sources into queryable staging tables

### Deliverables

1. **BigFix REST API Client**
   - Authenticate using API token (Bearer token auth)
   - Query endpoint inventory endpoint to fetch all computers + logged-on users
   - Handle pagination (if BigFix returns large result sets)
   - Implement retry logic (exponential backoff: 1s, 2s, 4s, 8s, max 60s for transient errors)
   - Timeout on requests (30s default, configurable)
   - Unit tests with mocked HTTP responses

2. **Axonious CSV Parser**
   - Read daily Axonious CSV from configured path
   - Validate schema (expect: email, firstName, lastName, title, department, adGroups, userId, entraid, any_custom_columns)
   - Handle CSV parsing errors gracefully (malformed lines, encoding issues)
   - Skip rows missing critical fields (email, title) with warning logged
   - Normalize data (trim whitespace, lowercase email, split adGroups on delimiter)

3. **DuckDB Staging Tables**
   - Create staging tables: `stg_bigfix_users` (computer_id, user_name, snapshot_date), `stg_axonious_users` (email, firstName, lastName, title, department, adGroups, userId, entraid, custom_cols...)
   - Load BigFix API response into `stg_bigfix_users`
   - Load Axonious CSV into `stg_axonious_users`
   - Add data quality metrics: row counts, null counts, distinct computer/user counts
   - Create indexes for fast joins in Phase 3

4. **Data Quality & Reconciliation**
   - Validate that BigFix user_name matches Axonious email (or provide mapping logic)
   - Flag mismatches and log with severity (info, warning, error)
   - Generate data quality report: % coverage, % nulls, % duplicates

5. **Tests**
   - Unit tests: CSV parsing (valid, malformed, missing columns), BigFix API retry logic, DuckDB table creation
   - Integration tests: end-to-end ingest (mock BigFix API Ã¢ÂÂ parse CSV Ã¢ÂÂ DuckDB tables populated)
   - Edge cases: empty CSV, API timeout, encoding errors, duplicate records

### Success Criteria

- [x] BigFix API client successfully queries and parses endpoint inventory
- [x] Axonious CSV is parsed and validated; data loaded to DuckDB
- [x] Staging tables contain expected columns and row counts
- [x] Data quality report is generated and logged
- [x] All tests pass; retry logic is validated with mock failures
- [x] API token is never logged or printed; secrets are handled securely

### Requirements Coverage

- FUN-01 (data ingestion from BigFix + Axonious)
- NFR-01 (performance: API batching, DuckDB query speed)
- NFR-02 (reliability: retry logic, error handling)
- NFR-03 (security: token handling)

### Plans (6 plans, 5 waves)

**Plans:** 6 plans

Plans:
- [ ] 02-01-PLAN.md - Wave 1 test stubs: 5 test files + conftest fixtures (Nyquist gate)
- [ ] 02-02-PLAN.md - Config + deps: requests/duckdb runtime deps, 3 new ConfigLoader fields (D-09)
- [ ] 02-03-PLAN.md - BigFixClient: HTTP Basic Auth (D-02), BESAPI XML parse, retry, Wagga filter
- [ ] 02-04-PLAN.md - AxoniousParser: csv.DictReader, required-field skip+warn, encoding fallback
- [ ] 02-05-PLAN.md - StagingManager (3 tables/3 indexes, single conn) + IdentityMatcher (3-strategy cascade)
- [ ] 02-06-PLAN.md - handle_run() wiring + D-20 ingestion_complete log + integration test + 90% coverage gate

---

## Phase 3: Role Engine

**Scope:** Role rule evaluation + user eligibility matching Ã¢ÂÂ results table  
**Duration:** 1 week  
**Goal:** Build the core matching logic; populate canonical results table (MVP gate)

### Deliverables

1. **Role Rule Evaluator**
   - Load role_definitions + role_rules from SQLite
   - For each role, build a SQL WHERE clause from rule conditions (e.g., title LIKE 'Developer' AND adGroup CONTAINS 'DEVOPS')
   - Support operators: EQUALS, CONTAINS, LIKE, IN, NOT_IN, GREATER_THAN, LESS_THAN
   - Support logic: AND (all conditions met), OR (any condition met)
   - Implement priority-based tie-breaking (if user matches multiple roles, highest priority wins)

2. **User-Role-Computer Matching**
   - Cross-join `stg_axonious_users` ÃÂ `stg_bigfix_users` on user_name Ã¢ÂÂ email
   - For each (user, computer) pair, evaluate all active roles (DuckDB SQL query)
   - Assign `matched_role` = highest-priority role for which user is eligible
   - If user is not eligible for any role, assign NULL or "NO_ROLE"
   - Output: (user_name, computer_id, matched_role, match_confidence, rule_ids_used)

3. **Results Table Population**
   - For each (user, computer, role) triple, determine if it's NEW, UPDATED, UNCHANGED, or REMOVED vs. previous results snapshot
   - Insert/update into SQLite `results` table with change_type, first_seen, last_seen, audit_ts
   - Maintain historical record: keep removed records with change_type='REMOVED' for 90 days for audit trail

4. **Audit Trail Recording**
   - Log to `audit_log` table: timestamp, user_name, computer_id, old_role, new_role, source_attributes (title, adGroups, rule_id), confidence
   - Include which role rules matched (for forensics)
   - Mark audit records with `phase='PHASE3'` to distinguish from later phases

5. **Tests**
   - Unit tests: role rule evaluation (AND/OR logic, operators, priority tie-breaking)
   - Integration tests: sample Axonious + BigFix data Ã¢ÂÂ role matching Ã¢ÂÂ results validation
   - Edge cases: user matches multiple roles (priority wins), no roles match (NULL), adGroup string parsing (comma-separated, pipe-separated)
   - Performance test: role matching for 10,000 users completes in < 2 minutes

### Success Criteria

- [x] Results table is populated with correct role assignments for sample data
- [x] Priority-based tie-breaking works correctly
- [x] Audit log records all role assignments with source attributes
- [x] Role matching query completes in < 2 minutes for 10,000 users
- [x] All tests pass; edge cases are covered
- [x] **MVP Gate Requirement:** Ingest + match Ã¢ÂÂ results table verified by manual spot-check

### Requirements Coverage

- FUN-03 (user-role matching)
- FUN-04 (results persistence)
- FUN-07 (extensibility)
- NFR-01 (performance)
- NFR-06 (scalability)

---

## Phase 4: Delta & Dispatch

**Scope:** Change detection + BigFix task dispatch + error handling  
**Duration:** 1 week  
**Goal:** Complete the automation loop (detect changes Ã¢ÂÂ trigger BigFix tasks)

### Deliverables

1. **Delta Detection**
   - Compare current `results` table with previous snapshot (retained from last execution)
   - Identify NEW (user-computer-role didn't exist), UPDATED (role changed), UNCHANGED, REMOVED records
   - Calculate affected computers per change: if user's role changed on 5 computers, all 5 are targets
   - Produce delta report: # NEW, # UPDATED, # REMOVED

2. **BigFix Task Dispatch**
   - For each NEW or UPDATED record, call BigFix REST API:
     - Endpoint: `POST /api/endpoint/{computer_id}/task`
     - Payload: `{ role: assigned_role, user_name: user_name, action: 'assign' }`
   - Implement batching: batch up to 50 dispatches per second (configurable) to avoid API throttling
   - Capture task_id from API response; record in `audit_log` table
   - Track dispatch status: PENDING, SUCCESS, FAILED, RETRYING

3. **Error Handling & Resilience**
   - If dispatch fails, retry up to 3 times with exponential backoff
   - Partial failure handling: if 100 dispatches are attempted and 5 fail, continue and log summary
   - On catastrophic failure (e.g., BigFix API down), queue failed dispatches to SQLite for retry in next execution
   - Update `audit_log` with final status (SUCCESS or FAILED + error code)

4. **Change Staging & Review** (optional for MVP; full GA feature)
   - Optionally support dry-run mode: detect changes but don't dispatch (log to audit_log with status='STAGED')
   - Optionally support approval workflow: flag large changes (e.g., > 100 users) for manual review before dispatch

5. **Tests**
   - Unit tests: delta detection (NEW vs UPDATED vs UNCHANGED), change counting
   - Integration tests: dispatch to mock BigFix API, verify request payload, capture task_id
   - Error scenario tests: API timeout, 5xx error, partial batch failure, retry logic
   - End-to-end tests: ingest Ã¢ÂÂ match Ã¢ÂÂ detect Ã¢ÂÂ dispatch with mock data

### Success Criteria

- [x] Delta detection correctly identifies NEW, UPDATED, UNCHANGED, REMOVED records
- [x] BigFix API dispatch calls succeed for all NEW/UPDATED records
- [x] Task IDs are captured and recorded in audit_log
- [x] Retry logic recovers from transient API failures
- [x] Partial failures are logged but don't halt execution
- [x] All tests pass; error scenarios are validated
- [x] **GA Gate Requirement:** Full end-to-end pipeline (ingest Ã¢ÂÂ match Ã¢ÂÂ detect Ã¢ÂÂ dispatch) tested and verified

### Requirements Coverage

- FUN-05 (delta detection, API dispatch)
- NFR-02 (reliability, error recovery)
- NFR-03 (security, audit trail)

---

## Phase 5: Testing & Deployment

**Scope:** Integration tests, performance validation, documentation, deployment package  
**Duration:** 1 week  
**Goal:** Production-ready system with comprehensive test coverage and operational docs

### Deliverables

1. **Integration Test Suite**
   - End-to-end test: full pipeline with realistic data (100+ users, 5+ roles, 20+ computers)
   - Regression test: ensure Phase 1-4 features don't break
   - API contract test: mock BigFix API, validate request format, response handling
   - DB schema migration test: upgrade from previous schema versions

2. **Performance & Load Testing**
   - Benchmark: ingest + match + detect for 5,000 users, 1,000 computers, 10 roles Ã¢ÂÂ target < 10 minutes
   - Benchmark: role matching query performance (SQL query plan optimization)
   - Memory profiling: DuckDB + SQLite memory footprint under load
   - Stress test: API dispatch batching (100+ concurrent dispatches)

3. **Documentation**
   - README.md: project overview, quick start, architecture diagram
   - INSTALLATION.md: Windows setup, Python 3.11 install, virtual env, dependencies
   - OPERATIONS.md: scheduled task setup (BigFix Task Scheduler), logs location, troubleshooting, alerting
   - API.md: BigFix API integration details, auth, error codes
   - CONTRIBUTING.md: dev setup, code style, testing requirements
   - ROLE_RULES_GUIDE.md: how to add new roles, rule syntax, examples

4. **Deployment Package**
   - Build wheel distribution (python -m build)
   - Docker image (optional for testing in isolated env)
   - Pre-flight checklist: config validation, permissions check, DB migration
   - Post-deployment smoke test: run `validate` command to verify setup

5. **Operational Readiness**
   - Alert/monitoring guidance: log parsing, performance metrics, API error rates
   - Backup strategy: SQLite DB backup before each execution
   - Rollback procedure: restore previous results table snapshot if needed
   - SLA documentation: uptime target, recovery time objective (RTO), recovery point objective (RPO)

6. **Final Tests & Sign-Off**
   - Code review: all code passes peer review (style, security, performance)
   - Security review: audit logging, token handling, API security
   - UAT: team/ops validates system against requirements
   - Smoke test in staging: full pipeline runs successfully

### Success Criteria

- [x] All unit + integration tests pass (>80% code coverage)
- [x] Performance benchmarks met: end-to-end < 10 minutes for 5,000 users
- [x] Documentation is complete and accurate (tested by fresh team member following INSTALLATION.md)
- [x] Deployment package is built and tested
- [x] Zero critical security issues identified in security review
- [x] **GA Gate:** System is production-ready; approved for deployment

### Requirements Coverage

- All functional requirements (FUN-01 through FUN-07)
- All non-functional requirements (NFR-01 through NFR-06)

---

## Phase Dependencies & Critical Path

```
Phase 1: Foundation
    Ã¢ÂÂÃ¢ÂÂÃ¢ÂÂ Phase 2: Data Ingestion
    Ã¢ÂÂ   Ã¢ÂÂÃ¢ÂÂÃ¢ÂÂ Phase 3: Role Engine Ã¢ÂÂ MVP Gate
    Ã¢ÂÂ       Ã¢ÂÂÃ¢ÂÂÃ¢ÂÂ Phase 4: Delta & Dispatch Ã¢ÂÂ GA Gate
    Ã¢ÂÂ           Ã¢ÂÂÃ¢ÂÂÃ¢ÂÂ Phase 5: Testing & Deploy Ã¢ÂÂ Release Gate
```

**Critical Path:** All phases are serial (each depends on previous). No parallel workstreams.

---

## Milestones & Gates

| Milestone | Gate | Criteria | Owner | Date (Target) |
|-----------|------|----------|-------|---|
| **MVP** | Phase 3 Complete | Ingest + match Ã¢ÂÂ results table; manual spot-check | Dev Team | Week 3 |
| **GA** | Phase 4 Complete | End-to-end pipeline tested; dispatch working | Dev Team | Week 4 |
| **Release** | Phase 5 Complete | Prod-ready; docs + tests + UAT passed | Dev Team + Ops | Week 5 |

---

## Risk Mitigation

| Risk | Phase | Mitigation |
|------|-------|-----------|
| BigFix API complexity | 2 | Start with mock API; validate schema early |
| Role rule complexity grows | 3 | Design extensible rule engine; version schema |
| Data quality issues (Axonious) | 2 | Implement strict validation; flag/skip bad rows |
| Performance regress under load | 5 | Benchmark early (Phase 3); optimize queries |
| API token leak | 1-4 | Never log token; use environment variables; audit access |

---

## Success Metrics (by Phase)

### Phase 1
- Project builds without errors
- Tests pass (>90% coverage)
- Config validation catches all invalid inputs

### Phase 2
- BigFix API client successfully retrieves data
- Axonious CSV parsed without data loss
- DuckDB staging tables created and indexed

### Phase 3
- Role matching produces correct results (>95% accuracy on spot-check)
- Results table populated; change_type logic verified
- Role matching query completes in < 2 minutes for 10,000 users

### Phase 4
- Delta detection correctly identifies changes
- BigFix API dispatch succeeds for all NEW/UPDATED records
- Retry logic recovers from transient failures

### Phase 5
- All tests pass (>80% coverage)
- Performance benchmarks met
- Documentation passes fresh-user test
- Zero critical security issues

---

**Next:** Run `/gsd-plan-phase 1` to begin Foundation phase detailed planning.
