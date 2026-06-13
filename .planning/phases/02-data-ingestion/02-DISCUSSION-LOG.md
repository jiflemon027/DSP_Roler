# Phase 2: Data Ingestion - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-06-13
**Phase:** 02-data-ingestion
**Areas discussed:** BigFix API shape, Identity join strategy, DuckDB lifecycle, HTTP client + retry

---

## BigFix API Shape

| Option | Description | Selected |
|--------|-------------|----------|
| BESAPI XML (standard) | Standard BigFix REST API — returns XML with BESAPI envelope | ✓ |
| JSON responses | Some deployments return JSON | |
| I'm not sure / need to check | Write adapter that tries JSON then XML | |

**User's choice:** BESAPI XML (standard)

---

| Option | Description | Selected |
|--------|-------------|----------|
| Custom relevance query via /api/query | POST with relevance expression, single call returns all | ✓ |
| Session relevance via /api/relevance | Different endpoint path | |
| Computer properties /api/computer/{id} | One call per computer | |
| You decide | Claude picks /api/query | |

**User's choice:** Custom relevance query via /api/query

---

| Option | Description | Selected |
|--------|-------------|----------|
| Basic auth — (name, logged on users) | Standard Basic auth | |
| Basic auth — include computer ID | Same auth + id in relevance | |
| Session token — POST /api/login first | Obtain session token, use for subsequent calls | ✓ |
| You decide | Claude picks Basic auth | |

**User's choice:** Session token — POST /api/login first

---

| Option | Description | Selected |
|--------|-------------|----------|
| (name of it, logged on users of it) of bes computers | Simple, name + users | |
| (id of it, name of it, logged on users of it) of bes computers | Include computer ID | |
| You decide — verbatim expression | Use expression as provided | ✓ |

**User's choice:** User provided the actual verbatim relevance expression (captured in D-04). Key insight: **Username is plain format — NO `DOMAIN\` prefix**. Results are `(computer_id, pipe-separated-usernames)`. The placeholder `"Wagga"` means no users logged on.

---

## Identity Join Strategy

| Option | Description | Selected |
|--------|-------------|----------|
| Email prefix match | Strip @domain, match to BigFix username | |
| userId column directly matches BigFix username | No transformation needed | |
| Entraid column — UPN prefix | Strip @domain from entraid | |
| All three, first positive match | Try in order: userId → email prefix → entraid prefix | ✓ |

**User's choice:** All three strategies, first positive match wins

---

| Option | Description | Selected |
|--------|-------------|----------|
| Skip silently + log at DEBUG | Most unmatched are service accounts | |
| Log as WARNING with user + computer ID | Flag for operator | |
| Collect into stg_unmatched DuckDB table | Persist for reporting | ✓ |

**User's choice:** Collect unmatched into stg_unmatched for reporting

---

| Option | Description | Selected |
|--------|-------------|----------|
| Case-insensitive; filter Wagga pre-match | Lowercase both sides | |
| Case-sensitive; filter Wagga pre-match | Preserve casing | ✓ |
| You decide | Claude picks case-insensitive | |

**User's choice:** Case-sensitive match. Filter "Wagga" before matching.

---

## DuckDB Lifecycle

| Option | Description | Selected |
|--------|-------------|----------|
| In-memory | duckdb.connect(':memory:'), recreated each run | ✓ |
| File-backed | Persists between runs, inspectable | |

**User's choice:** In-memory (Recommended)

---

| Option | Description | Selected |
|--------|-------------|----------|
| Required at startup | Add axonious_csv_path to _REQUIRED_FIELDS | ✓ |
| Optional, validated at ingest time | Skip at startup | |
| You decide | Claude picks required | |

**User's choice:** Required at startup — fail if missing or not readable

---

| Option | Description | Selected |
|--------|-------------|----------|
| Separate tables (stg_bigfix_computers + stg_axonious_users + stg_unmatched) | Clean separation | |
| One flat table stg_user_computer | Pre-joined | |
| You decide | Claude decides table structure | ✓ |

**User's choice:** Claude's discretion — three separate tables chosen (stg_bigfix_computers, stg_axonious_users, stg_unmatched)

---

## HTTP Client + Retry

| Option | Description | Selected |
|--------|-------------|----------|
| Add 'requests' as runtime dependency | Cleaner session token auth | ✓ |
| Use stdlib urllib only | Zero runtime deps | |
| You decide | Claude picks requests | |

**User's choice:** Add 'requests' as explicit runtime dependency

---

| Option | Description | Selected |
|--------|-------------|----------|
| verify=False with warning log | Pragmatic for enterprise self-signed certs | |
| Configurable: verify=True default, allow ssl_verify=false in config | Clean security posture | ✓ |
| Accept custom CA bundle path in config | Most secure | |

**User's choice:** Configurable — ssl_verify: true default, operators set false for self-signed certs

---

| Option | Description | Selected |
|--------|-------------|----------|
| Manual retry loop in BigFixClient | Simple, testable | ✓ |
| urllib3.Retry + HTTPAdapter | Less code, hides behavior | |
| You decide | Claude picks manual | |

**User's choice:** Manual retry loop (Recommended) — easier to unit-test and log individual retries

---

## Claude's Discretion

- DuckDB staging table column ordering and exact SQL DDL
- Whether to use duckdb.connect() as context manager or pipeline-lifetime connection
- File layout under src/bigfix_rolesync/ingest/ (bigfix_client.py, axonious_parser.py, staging.py)
- Whether BigFixClient stores session token on instance or re-authenticates per call

## Deferred Ideas

None — discussion stayed within phase scope.
