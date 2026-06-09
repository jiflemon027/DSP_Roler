---
version: 1.0.0
status: ACTIVE
last_updated: 2026-06-09
---

# BigFix-RoleSync Requirements

## Functional Requirements

### Data Ingestion (FUN-01)
- **FUN-01.1:** Authenticate to BigFix REST API using API token
- **FUN-01.2:** Query BigFix endpoint inventory to retrieve logged-on user per computer (daily snapshot)
- **FUN-01.3:** Parse daily Axonious CSV file (email, firstName, lastName, title, department, AD groups, userID, Entra ID)
- **FUN-01.4:** Validate CSV schema; skip rows with missing critical fields (email, title, AD groups)
- **FUN-01.5:** Load data into DuckDB staging tables for querying

### Role Definition & Storage (FUN-02)
- **FUN-02.1:** SQLite `role_definitions` table stores role metadata (role_id, role_name, description, priority, active_flag)
- **FUN-02.2:** SQLite `role_rules` table stores eligibility conditions (role_id, condition_type, condition_value, operator)
  - Supported condition types: ad_group_contains, title_contains, department_equals, report_to_contains, etc.
- **FUN-02.3:** Support up to 10+ role types (DB Developers, IT Support, DB Administrators, Marketing, Engineering, IT Developers, etc.)
- **FUN-02.4:** New roles can be added by inserting rows into SQLite; zero code changes required

### User-Role Matching (FUN-03)
- **FUN-03.1:** Evaluate role eligibility for each Axonious user against all active role rules using AND/OR logic
- **FUN-03.2:** Use priority field to break ties (highest priority wins if user matches multiple roles)
- **FUN-03.3:** Cross-reference Axonious users with BigFix logged-on-users to build user-role-computer triples
- **FUN-03.4:** Assign `eligible_role` to each user-computer pair based on matched role rules

### Results Persistence (FUN-04)
- **FUN-04.1:** SQLite `results` table stores canonical user-role-computer mapping:
  - Columns: user_name, computer_id, assigned_role, first_seen (timestamp), last_seen (timestamp), change_type (NEW|UPDATED|UNCHANGED|REMOVED)
- **FUN-04.2:** On each execution, compare new results against previous snapshot to detect changes
- **FUN-04.3:** Record change_type: NEW (user-role-computer didn't exist), UPDATED (role changed), UNCHANGED (same role), REMOVED (user no longer on computer)

### Change Detection & API Dispatch (FUN-05)
- **FUN-05.1:** Calculate delta between current results and previous results table
- **FUN-05.2:** For each NEW or UPDATED record, extract target computer_id and assigned_role
- **FUN-05.3:** Call BigFix REST API to dispatch a task to the endpoint (computer_id) with role assignment payload
- **FUN-05.4:** Capture task_id returned by BigFix API and store in audit log
- **FUN-05.5:** Log API response status, task_id, and timestamp for each dispatch

### Audit & Logging (FUN-06)
- **FUN-06.1:** File-based audit log (audit.log) records every role assignment/change:
  - Timestamp, user_name, computer_id, old_role, new_role, source_attributes (title, ad_groups), task_id, status
- **FUN-06.2:** Execution log (execution.log) records each run: start_time, rows_processed, changes_detected, changes_dispatched, end_time, duration, status
- **FUN-06.3:** Error log (error.log) records any failures: exception type, traceback, data context, recovery action
- **FUN-06.4:** SQLite `audit_log` table duplicates critical audit events (queryable, immutable)
- **FUN-06.5:** Logs must be human-readable and include sufficient context for forensic analysis

### Extensibility (FUN-07)
- **FUN-07.1:** Role definition table schema allows adding new role types without code deployment
- **FUN-07.2:** Role rules support additional Axonious columns dynamically (schema migration friendly)
- **FUN-07.3:** New condition types can be added to role_rules table without code changes (e.g., custom_attribute_1 CONTAINS "value")
- **FUN-07.4:** Audit trail captures which columns were used for each role decision (traceability)

---

## Non-Functional Requirements

### Performance (NFR-01)
- **NFR-01.1:** End-to-end execution (ingest → match → detect → dispatch) completes in < 10 minutes for 10,000 users
- **NFR-01.2:** BigFix API calls are batched where possible; no more than 1 call per second to avoid throttling
- **NFR-01.3:** DuckDB queries must complete in < 2 minutes for role matching (1,000+ users with 5+ role rules)
- **NFR-01.4:** SQLite inserts/updates must not block for > 100ms (use transactions appropriately)

### Reliability & Availability (NFR-02)
- **NFR-02.1:** System operates unattended on daily schedule; 99% uptime during scheduled window
- **NFR-02.2:** Failed API calls trigger automatic retry (exponential backoff: 1s, 2s, 4s, 8s, max 60s)
- **NFR-02.3:** Partial failures (e.g., dispatch fails for 2 of 100 computers) do not halt execution; all succeed-or-fail results logged
- **NFR-02.4:** All errors are gracefully caught; system exits with error code and comprehensive log message
- **NFR-02.5:** No data is lost if process crashes mid-execution (transactions ensure atomic writes to SQLite)

### Security (NFR-03)
- **NFR-03.1:** BigFix API token stored in secure config file; not logged or printed to stdout
- **NFR-03.2:** All role assignments logged with audit trail (who, what, when, why)
- **NFR-03.3:** No unauthorized role assignments; all changes derive from role_rules table (tamper-evident)
- **NFR-03.4:** Audit logs are immutable and time-locked (append-only)
- **NFR-03.5:** All data remains on Root Server; no external API calls (no internet required)
- **NFR-03.6:** SQLite database file permissions restrict read/write to system service account only

### Operational (NFR-04)
- **NFR-04.1:** System is self-contained; runs on Windows with Python 3.11+ and no external database servers
- **NFR-04.2:** Deployment is single-file executable or package; configuration via config.json
- **NFR-04.3:** Scheduled via BigFix Task Scheduler (daily at configurable time)
- **NFR-04.4:** Logs are rotated daily; old logs archived to `logs/` directory
- **NFR-04.5:** No manual intervention required during normal operation

### Maintainability (NFR-05)
- **NFR-05.1:** Code is documented with docstrings; architecture is described in README.md
- **NFR-05.2:** Unit tests cover all role matching logic and API wrappers (>80% coverage)
- **NFR-05.3:** Integration tests validate end-to-end data flow and BigFix API calls
- **NFR-05.4:** New team members can deploy and operate system within 1 day (documentation quality metric)

### Scalability (NFR-06)
- **NFR-06.1:** System handles 5,000-50,000 users with role rules (phased growth)
- **NFR-06.2:** DuckDB memory footprint must remain < 4 GB for 50,000 users (in-process)
- **NFR-06.3:** SQLite database file growth is < 100 MB per quarter (result + audit tables)

---

## Epic Mapping

### Epic: Foundation & Infrastructure (E1)
- FUN-02, FUN-06 (role definitions, audit infrastructure)
- NFR-04, NFR-05 (self-contained, documented)
- **Phase:** 1

### Epic: Data Ingestion (E2)
- FUN-01 (BigFix API, Axonious parser)
- NFR-01, NFR-02 (performance, error handling)
- **Phase:** 2

### Epic: Role Matching Engine (E3)
- FUN-03, FUN-04, FUN-07 (matching, results, extensibility)
- NFR-01, NFR-06 (performance, scalability)
- **Phase:** 3

### Epic: Change Detection & Dispatch (E4)
- FUN-05 (delta detection, API dispatch)
- NFR-02, NFR-03 (reliability, security)
- **Phase:** 4

### Epic: Testing & Deployment (E5)
- NFR-02, NFR-04, NFR-05 (reliability, operations, maintainability)
- **Phase:** 5

---

## Success Metrics

| Metric | Target | How Measured |
|--------|--------|--------------|
| Role match accuracy | 95%+ | Spot-check sample of 100 users vs. manual review |
| Task dispatch success rate | 99%+ | API response 200 / total dispatches |
| Execution time | < 10 min | Log elapsed time per run |
| Audit coverage | 100% | Every role assignment in audit.log |
| Code coverage | ≥ 80% | pytest coverage report |
| Time to add new role | < 5 min | SQLite insert + test → no code deploy |

---

**Next:** Roadmap defines phases to deliver these requirements.
