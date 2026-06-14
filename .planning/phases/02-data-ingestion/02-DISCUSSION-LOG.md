# Phase 2: Data Ingestion - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-06-14 (update session; original: 2026-06-13)
**Phase:** 02-data-ingestion
**Areas discussed (original session 2026-06-13):** BigFix API shape, Identity join strategy, DuckDB lifecycle, HTTP client + retry
**Areas discussed (update session 2026-06-14):** Auth mechanism correction, Missing bigfix_api_username field, Ingestion pipeline reporting

---

## Original Session (2026-06-13)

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
**Note:** Corrected in update session (2026-06-14) — see "Auth Mechanism Correction" below.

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

## Update Session (2026-06-14)

## Auth Mechanism Correction

**Context:** D-02 in the original CONTEXT.md said "POST to /api/login first to obtain a session cookie/token". Research discovered this was incorrect — BigFix REST API uses HTTP Basic Auth directly.

### Auth mechanism

| Option | Description | Selected |
|--------|-------------|----------|
| HTTP Basic Auth | `requests.Session(auth=(username, api_token))` — credentials sent on every request. No `/api/login` call. Confirmed by BigFix developer docs. | ✓ |
| Session token via /api/login | POST credentials to /api/login first, get a cookie/session token, use for subsequent calls. | |
| Both work — use Basic Auth | Environment supports both; Basic Auth is simpler. | |

**User's choice:** HTTP Basic Auth
**Notes:** The "session token" language in the original D-02 referred to `requests.Session` connection pooling benefits, not a cookie-based login flow. This is a correction for accuracy.

### Credential type

| Option | Description | Selected |
|--------|-------------|----------|
| Windows account password | The token in config.json is the Windows account password. Same credentials as BigFix Console login. | ✓ |
| Separately generated API key | A dedicated API key from BigFix Console settings. | |
| Generic credential | Treat it as a generic credential — implementation doesn't depend on type. | |

**User's choice:** Windows account password

### Account type

| Option | Description | Selected |
|--------|-------------|----------|
| Dedicated service account | A specific Windows service account (e.g. svc_bigfix_rolesync) owns the credentials. | ✓ |
| Named individual's account | A specific person's Windows credentials. | |
| Decided by operators | Implementation doesn't care — operational decision. | |

**User's choice:** Dedicated service account
**Notes:** Username format is plain Windows account name (no `DOMAIN\` prefix).

---

## Missing bigfix_api_username Field

**Context:** Research resolved assumption A2 by adding `bigfix_api_username` to Plan 02-02, but this decision was never written back into CONTEXT.md.

### Username format

| Option | Description | Selected |
|--------|-------------|----------|
| Plain Windows account name | e.g. 'svc_bigfix_rolesync' — no domain prefix. Standard for local account BigFix auth. | ✓ |
| DOMAIN\username format | e.g. 'CORP\svc_bigfix_rolesync' — needed for domain-joined BigFix requiring domain prefix. | |
| Email format | e.g. 'svc_bigfix@corp.com' — uncommon; for Azure AD/Entra ID BigFix integration. | |

**User's choice:** Plain Windows account name (no domain prefix)

### Config field treatment

| Option | Description | Selected |
|--------|-------------|----------|
| Config.json only — no env override | Username is not sensitive — require it in config.json with no env var override. | ✓ |
| BIGFIX_USERNAME env var override | Consistent with Phase 1 D-05 pattern; useful for CI/containerized environments. | |
| Yes, also in _SENSITIVE_FIELDS | Username is sensitive — redact from logs like bigfix_api_token. | |

**User's choice:** Config.json only — no environment variable override
**Notes:** `bigfix_api_username` is NOT added to `_SENSITIVE_FIELDS` (not sensitive) and NOT added to `_ENV_OVERRIDES`. It joins `_REQUIRED_FIELDS` alongside `axonious_csv_path` and `ssl_verify`.

---

## Ingestion Pipeline Reporting

**Context:** Nothing in CONTEXT.md or plans specified what the pipeline should log at completion as a success signal for operators.

### Completion summary format

| Option | Description | Selected |
|--------|-------------|----------|
| Row counts + match stats | Log: BigFix computers fetched, Axonious users loaded, matched pairs, unmatched count, elapsed time. | ✓ |
| Just a completion message | 'Ingestion complete' with elapsed time only. Minimal. | |
| Full data quality report | Everything: row counts, null counts, duplicate counts, match rate, unmatched breakdown. | |

**User's choice:** Row counts + match stats

### Unmatched count severity

| Option | Description | Selected |
|--------|-------------|----------|
| INFO level — expected and normal | Service accounts/admin accounts not in Axonious are expected. Log at INFO, not WARNING. | ✓ |
| WARNING if unmatched > threshold | INFO normally; WARNING if unmatched count exceeds configurable threshold (e.g. >20%). | |
| Always WARNING | Any unmatched users flagged at WARNING in summary. | |

**User's choice:** INFO level — expected and normal
**Notes:** Consistent with D-12/D-13 (no per-row WARNING). Extends that principle to the summary.

### Log entry structure

| Option | Description | Selected |
|--------|-------------|----------|
| Single structured JSON entry | One INFO line: `{"event": "ingestion_complete", "bigfix_rows": N, ...}`. Machine-parseable. | ✓ |
| Multiple individual log lines | Separate INFO lines for each metric. More human-readable, harder to parse. | |
| You decide | Claude picks the format that fits Phase 1 logging best. | |

**User's choice:** Single structured JSON entry
**Notes:** Consistent with Phase 1 D-02 JSON-per-line log format. Machine-parseable and grep-friendly.

---

## Claude's Discretion

- Staging table column ordering and exact SQL DDL (within D-15 schema)
- Whether to use `duckdb.connect()` as a context manager or hold open for the pipeline lifetime
- File layout under `src/bigfix_rolesync/ingest/`
- Whether `BigFixClient` stores the session in the instance or re-authenticates per call

## Deferred Ideas

None — discussion stayed within phase scope.
