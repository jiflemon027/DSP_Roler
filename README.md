# BigFix-RoleSync

> Automated identity and access management orchestrator for the BigFix Root Server

## Quick Start

1. **Read the charter:**
   ```bash
   cat .planning/PROJECT.md
   ```

2. **Review roadmap & requirements:**
   ```bash
   cat .planning/ROADMAP.md
   cat .planning/REQUIREMENTS.md
   ```

3. **Start Phase 1 planning:**
   ```bash
   /gsd-plan-phase 1
   ```

## What This Does

BigFix-RoleSync automatically:
- Ingests user data from **BigFix** (computers + logged-on users) and **Axonious** (directory attributes)
- Evaluates role eligibility based on **SQLite role definition rules** (AD group, title, department, etc.)
- Detects **user-role-computer changes daily**
- Triggers **BigFix API tasks** to enforce role assignments on endpoints
- Maintains **immutable audit trails** for compliance

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Language | Python 3.11+ |
| Data Transform | DuckDB (SQL-native ETL) |
| Persistence | SQLite (role definitions + results) |
| Integration | BigFix REST API |
| Scheduling | Windows Task Scheduler |
| Logging | File-based (rotation + audit table) |

## Architecture

```
┌─ BigFix REST API (endpoint inventory)
│
├─→ DuckDB (staging + role matching)
│   ├─ stg_bigfix_users (computers + logged-on users)
│   ├─ stg_axonious_users (directory attributes)
│   └─ Role evaluation (eligibility matching)
│
├─→ SQLite (persistent storage)
│   ├─ role_definitions (role metadata + rules)
│   ├─ results (user-role-computer mapping)
│   └─ audit_log (all changes, immutable)
│
└─→ BigFix API (task dispatch on changes)
```

## Project Status

**Phase:** Planning  
**Timeline:** 5 weeks (1 week per phase)  
**MVP Gate:** Phase 3 (read-only: ingest + match)  
**GA Gate:** Phase 5 (full automation + testing)

### Phases

| Phase | Name | Duration | Deliverable |
|-------|------|----------|-------------|
| 1 | Foundation | 1 week | CLI + DB schema + logging |
| 2 | Data Ingestion | 1 week | BigFix + Axonious parsers |
| 3 | Role Engine | 1 week | Role matching + results table (MVP) |
| 4 | Delta & Dispatch | 1 week | Change detection + API dispatch (GA) |
| 5 | Testing & Deploy | 1 week | Integration tests + production package |

## Key Features

- ✅ **Self-contained:** No external database servers; everything on BigFix Root Server
- ✅ **Auditable:** Every role assignment logged with source attributes and task ID
- ✅ **Extensible:** New roles added via SQLite (zero code changes)
- ✅ **Resilient:** Automatic retry on API failures; partial failure handling
- ✅ **Performant:** End-to-end pipeline < 10 minutes for 10,000 users
- ✅ **Secure:** API token never logged; all changes encrypted audit trail

## Documentation

- **[PROJECT.md](.planning/PROJECT.md)** — Project charter, vision, architecture
- **[REQUIREMENTS.md](.planning/REQUIREMENTS.md)** — Functional + non-functional requirements
- **[ROADMAP.md](.planning/ROADMAP.md)** — Phase definitions, success criteria, risks
- **[STATE.md](.planning/STATE.md)** — Project state, decisions, open questions

## Getting Started

### Prerequisites

- Python 3.11+
- Windows OS (tested on Server 2019+)
- BigFix Root Server access (API endpoint + token)
- SQLite command-line tools (optional, for debugging)

### Setup

```bash
# Clone the repository
cd d:\Gits\DSP_Roler

# Review project charter
cat .planning/PROJECT.md

# Start Phase 1 planning
/gsd-plan-phase 1
```

## Development Workflow

Each phase follows GSD (Get Shit Done) methodology:

1. **Plan** — Define tasks, dependencies, success criteria
2. **Execute** — Implement + test
3. **Review** — Code review + security audit
4. **Verify** — Integration tests + UAT
5. **Deploy** — Commit + documentation

## Team

- **Lead Engineer:** Architecture, API integration, code review
- **Developer 1:** Data ingestion (BigFix API, Axonious parser)
- **Developer 2:** Role engine + delta detection + testing

## Contact

- **Slack:** #bigfix-rolesync
- **Issues:** GitHub Issues
- **Docs:** See `.planning/` directory

---

**Next:** Read [PROJECT.md](.planning/PROJECT.md) for full project charter, then run `/gsd-plan-phase 1` to begin.
