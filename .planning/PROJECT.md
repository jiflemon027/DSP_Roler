---
project_name: BigFix-RoleSync
version: 1.0.0
status: ACTIVE
created: 2026-06-09
owner: Team
tech_stack: Python + DuckDB + SQLite + BigFix REST API
---

# BigFix-RoleSync Project Charter

## Executive Summary

BigFix-RoleSync is an automated identity and access management (IAM) orchestrator that runs on the BigFix Root Server. It ingests user and role data from three sources (BigFix inventory, Axonious directory, and a local role definition table), detects user-role changes daily, and automatically dispatches BigFix tasks to endpoints to enforce role assignments.

**Goal:** Replace manual user-role provisioning with an automated, auditable, self-service-extensible system that discovers role eligibility from AD group membership and extended attributes, persists the canonical user-role-computer mapping, and triggers immediate enforcement on all affected endpoints.

---

## Vision

Enable security and IT operations teams to:
1. Define roles once in a local SQLite database via business rules (AD group, title, department, etc.)
2. Automatically identify eligible users daily from Axonious extended attributes
3. Detect changes to user-role-computer relationships in real time
4. Trigger BigFix tasks immediately to enforce role assignments without manual intervention
5. Audit every change with timestamps, source attributes, and task IDs

---

## In Scope

**Core Functionality:**
- Ingest BigFix endpoint inventory (computer names, user logins, daily snapshots)
- Parse daily Axonious CSV (email, firstName, lastName, title, department, AD groups, userID, Entra ID)
- Query local SQLite role definition table to evaluate role eligibility rules
- Populate results table: `(user_name, computer_id, assigned_role, last_seen, change_type, audit_trail)`
- Detect delta changes since previous execution
- Call BigFix REST API to dispatch tasks to endpoints where changes occurred
- Maintain audit logs (file-based) with full traceability

**Infrastructure:**
- Runs entirely on BigFix Root Server (Windows)
- Self-contained (no external internet access)
- Daily scheduled execution
- Extensible role definition (new roles, new Axonious columns)

---

## Out of Scope

- Role definition UI/web portal (roles are defined in SQLite; extensibility via schema migrations)
- Real-time streaming (daily batch is acceptable for MVP)
- Multi-forest Active Directory support (single forest assumed)
- SAML/OAuth external identity federation
- User password management or provisioning

---

## Success Criteria

1. **Functional:** Identifies 95%+ of eligible users for defined roles within 24 hours of Axonious refresh
2. **Reliability:** 99% uptime during scheduled daily window; all task dispatches logged and auditable
3. **Speed:** End-to-end execution (ingest → detect → dispatch) completes in < 10 minutes
4. **Safety:** Zero unauthorized role assignments; all changes reversible via audit trail
5. **Maintainability:** New roles can be added by updating SQLite schema + rule definitions; zero code changes
6. **Extensibility:** Supports 10+ role types and 20+ Axonious columns without refactoring

---

## Stakeholders

- **Product Owner:** Security/IAM team
- **Ops/Delivery:** BigFix admin (configures daily task + monitors logs)
- **Dev Team:** 2-3 engineers (Python + DuckDB + SQLite)
- **Security:** Must audit all changes; sign-off on API scope

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   BigFix Root Server (Windows)               │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌─ Orchestrator (Python)                                    │
│  │                                                            │
│  ├─→ BigFix REST API                                         │
│  │   └─→ Query endpoint inventory (computers, logins)        │
│  │                                                            │
│  ├─→ Axonious CSV Loader (daily ETL drop)                    │
│  │   └─→ Parse & stage user attributes                       │
│  │                                                            │
│  ├─→ DuckDB (Data warehouse)                                 │
│  │   ├─ Fact: logged-on users (computer_id, user_name)       │
│  │   ├─ Fact: Axonious extended attributes (user_name, ...)  │
│  │   └─ Dim: Role definitions (rule_id, role, conditions)    │
│  │                                                            │
│  ├─→ SQLite (Persistent storage)                             │
│  │   ├─ Table: role_definitions (role, rule, priority)       │
│  │   ├─ Table: results (user_name, computer_id, role, ts)    │
│  │   └─ Table: audit_log (user, role, computer, action, ts)  │
│  │                                                            │
│  └─→ BigFix Task Dispatcher (REST API)                       │
│      └─→ POST /api/endpoint/{endpoint_id}/task (on delta)    │
│                                                               │
│  File Logs: execution.log, audit.log, errors.log             │
│                                                               │
└─────────────────────────────────────────────────────────────┘
```

---

## Tech Stack Rationale

| Component | Choice | Rationale |
|-----------|--------|-----------|
| **Language** | Python 3.11+ | Cross-platform, rich data libraries (pandas, duckdb), easy for small team |
| **Data Transform** | DuckDB | SQL-native for complex joins/aggregations; in-process; no server dependency |
| **Persistent Store** | SQLite | Self-contained; no external DB required; role definitions + results in one file |
| **BigFix Integration** | REST API wrapper | Native BigFix capability; token auth; transactional task dispatch |
| **Scheduling** | BigFix Task Scheduler | Native to Root Server; monitor via BigFix console |
| **Audit Trail** | File-based logs | Immutable, queryable, no external dependency |

---

## Delivery Roadmap (5 weeks)

| Phase | Goal | Duration |
|-------|------|----------|
| **1: Foundation** | Project scaffold, SQLite schema, audit infrastructure | 1 week |
| **2: Data Ingestion** | BigFix REST API client, Axonious CSV parser, DuckDB staging | 1 week |
| **3: Role Engine** | Role rule evaluation, user eligibility matching | 1 week |
| **4: Delta Detection & API** | Change detection, BigFix task dispatch, error handling | 1 week |
| **5: E2E Testing & Deployment** | Integration tests, performance validation, documentation, deployment | 1 week |

**MVP Milestone:** Phase 3 (read-only PoC: ingest + evaluate → results table)  
**GA Release:** Phase 5 (full automation: detection + dispatch + audit)

---

## Team Structure

- **Lead Engineer:** Owns architecture, API integration, code review
- **Developer 1:** Data ingestion (BigFix API, Axonious parser)
- **Developer 2:** Role engine + delta detection + testing

---

## Risk Register

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|-----------|
| BigFix API throttling | Medium | High | Implement backoff/retry; batch requests |
| Axonious data quality (missing fields) | Medium | Medium | Validate schema on load; skip incomplete records |
| Role rule complexity grows | Low | Medium | Version rule schema; document rule DSL |
| Role changes cause endpoint churn | Low | Medium | Dry-run mode before dispatch; change review |

---

## Assumptions

- BigFix REST API is available and stable
- Axonious CSV is delivered daily with consistent schema
- SQLite database lives on Root Server with read/write permissions
- Python 3.11+ runtime is available on Root Server
- No external internet access required (all data local)
- Small team (2-3) can operate this in production

---

## Open Questions

- [ ] What is the expected user count per day? (affects DuckDB memory footprint)
- [ ] How many role types should MVP support? (pilot: 6; growth: 20+)
- [ ] Should changes be staged for approval before dispatch? (auto-dispatch vs. manual review)
- [ ] Is a read-only UI dashboard needed? (out of scope for Phase 1)

---

## Current State

**Phase 1: Foundation — Complete** (2026-06-12)
- Python scaffold, SQLite schema (4 tables, WAL mode), JSON logging (3 rotating handlers), argparse CLI (4 subcommands), dual-write audit logger
- 119 tests at 95.5% coverage
- `pip install -e .` and `python -m bigfix_rolesync --help` both work
- Requirements validated: FUN-02, FUN-06, NFR-04, NFR-05

**Phase 2: Data Ingestion — Next**

---

**Last updated:** 2026-06-12
