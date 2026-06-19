---
phase: 02-data-ingestion
reviewed: 2026-06-18T00:00:00Z
depth: standard
files_reviewed: 17
files_reviewed_list:
  - config/config.template.json
  - pyproject.toml
  - src/bigfix_rolesync/__main__.py
  - src/bigfix_rolesync/config/loader.py
  - src/bigfix_rolesync/ingest/__init__.py
  - src/bigfix_rolesync/ingest/axonious_parser.py
  - src/bigfix_rolesync/ingest/bigfix_client.py
  - src/bigfix_rolesync/ingest/identity_matcher.py
  - src/bigfix_rolesync/ingest/staging.py
  - tests/conftest.py
  - tests/test_axonious_parser.py
  - tests/test_bigfix_client.py
  - tests/test_config_loader.py
  - tests/test_identity_matcher.py
  - tests/test_ingest_integration.py
  - tests/test_main_handlers.py
  - tests/test_staging.py
findings:
  critical: 2
  warning: 4
  info: 3
  total: 9
status: issues_found
---

# Phase 02: Data Ingestion — Code Review Report

**Reviewed:** 2026-06-18T00:00:00Z
**Depth:** standard
**Files Reviewed:** 17
**Status:** issues_found

## Summary

This phase implements the data ingestion pipeline: BigFix REST API client, Axonious CSV parser,
DuckDB staging layer, identity matcher, and CLI handlers. The overall architecture is sound —
the single-connection rule (D-16) is consistently respected, sensitive fields are kept out of
logs, and the retry/backoff logic is correct in the common case. Two correctness bugs were
identified: an encoding-fallback design flaw that produces duplicate rows, and a matched-count
arithmetic error in the pipeline log event. Four additional warnings cover type confusion,
missing deduplication of matched usernames, an unchecked None path in retry logic, and a
fragile timestamp filter.

---

## Critical Issues

### CR-01: Encoding Fallback Produces Duplicate Rows When First Encoding Fails Mid-File

**File:** `src/bigfix_rolesync/ingest/axonious_parser.py:74-89`

**Issue:** The `rows` accumulator list is allocated outside the encoding retry loop. If the
first encoding (`utf-8-sig`) successfully reads N rows before hitting a `UnicodeDecodeError`
part-way through the file, those N rows are already in `rows`. The second encoding (`cp1252`)
then starts a fresh read of the same file from byte 0 and appends its rows to the same list.
The result is up to N duplicate rows in the returned list — every row before the bad byte
appears twice. Downstream, `StagingManager.load_bigfix_computers` performs no deduplication,
so duplicates propagate into `stg_bigfix_computers` and corrupt the `bigfix_rows` count in
the D-20 log event.

This only triggers when the input CSV contains a non-UTF-8 byte that is not near the
beginning of the file (e.g., a Windows-1252 special character in row 500 of a 1000-row file).
It is a silent correctness failure — no error is raised and the caller receives wrong data.

**Fix:** Reset `rows` to an empty list at the start of each encoding attempt, or restructure
so the successful encoding's results are returned directly:

```python
rows: list[dict] = []

for encoding in _ENCODINGS:
    rows = []          # reset before each attempt
    try:
        with path.open("r", encoding=encoding, newline="") as fh:
            reader = csv.DictReader(fh)
            for lineno, row in enumerate(reader, start=2):
                accepted = self._process_row(row, lineno)
                if accepted is not None:
                    rows.append(accepted)
        used_encoding = encoding
        break          # success — rows is complete and clean
    except UnicodeDecodeError:
        if encoding == _ENCODINGS[-1]:
            raise
```

---

### CR-02: `matched` Count Is Wrong When a BigFix Username Appears on Multiple Computers

**File:** `src/bigfix_rolesync/__main__.py:184-189`

**Issue:** The D-20 log event computes `matched` as:

```python
matched = bigfix_rows - unmatched
```

`bigfix_rows = len(bf_records)` counts every BigFix record including duplicates — the same
username can appear on multiple computers and generate multiple records (e.g., a shared service
account logged on to 10 machines yields 10 records). `stg_unmatched` stores at most one row
per unique unmatched username (by design, D-13 deduplication in `IdentityMatcher`). So if a
username is unmatched on 10 computers, `unmatched` is 1 but `bigfix_rows` is 10, and
`matched = 10 - 1 = 9`, which is wrong — no row was matched.

Conversely, if a matched username appears on 5 computers, those 5 records are counted in
`bigfix_rows` but contribute 0 to `unmatched`, inflating `matched` by 5. The logged
`matched`/`unmatched` values will not add up to `bigfix_rows` in any consistent way.

**Fix:** Use the actual count of distinct matched usernames rather than the difference:

```python
bigfix_rows = len(bf_records)
axonious_rows = len(ax_rows)
unmatched = staging_conn.execute(
    "SELECT COUNT(*) FROM stg_unmatched"
).fetchone()[0]
# Count distinct BigFix usernames that resolved successfully
matched = staging_conn.execute(
    "SELECT COUNT(DISTINCT user_name) FROM stg_bigfix_computers "
    "WHERE user_name NOT IN (SELECT bigfix_username FROM stg_unmatched)"
).fetchone()[0]
```

Or if the intent is to count record-level pairs, make `stg_unmatched` store one row
per (computer_id, username) pair and remove the dedup logic in `IdentityMatcher`.

---

## Warnings

### WR-01: `bool` Passes `isinstance` Check for `(int, float)` — Timeout Can Be `True`/`False`

**File:** `src/bigfix_rolesync/config/loader.py:43-58, 183-196`

**Issue:** In Python, `bool` is a subclass of `int`, so `isinstance(True, (int, float))` is
`True`. The config field `bigfix_timeout_sec` is validated against `(int, float)`, meaning a
config file containing `"bigfix_timeout_sec": true` (JSON boolean) passes validation. The
value `True` evaluates to `1` in arithmetic, so the timeout would be set to 1 second — a
silent misconfiguration. The range check `timeout <= 0` does not catch `True` (which equals
1) or `False` (which would be caught since 0 is not > 0, but the type check lets it through
first).

Similarly, `dry_run` is expected to be `bool`, but `"dry_run": 1` (JSON integer) would pass
`isinstance(1, bool)` — wait, `isinstance(1, bool)` is `False` so that direction is safe.
The direction that is unsafe is `bool` where `int` is expected.

**Fix:** Add explicit `bool` exclusion for numeric fields:

```python
for field, expected_type in _REQUIRED_FIELDS.items():
    if field not in config:
        continue
    value = config[field]
    # Exclude bool from numeric checks: isinstance(True, int) is True in Python
    if expected_type in ((int, float), int, float) and isinstance(value, bool):
        errors.append(
            f"Field '{field}' must be {expected_type}, got bool"
        )
        continue
    if not isinstance(value, expected_type):
        ...
```

---

### WR-02: Matched Usernames Not Tracked in `seen_usernames` — Redundant Re-Processing

**File:** `src/bigfix_rolesync/ingest/identity_matcher.py:98-123`

**Issue:** `seen_usernames` is only populated when a username is unmatched (line 123:
`seen_usernames.add(username)` inside `if not matched`). A username that matches on the
first occurrence is not added to `seen_usernames`. If the same matched username appears on
20 different computers in `bigfix_rows`, `IdentityMatcher.match()` builds the lookup
dictionaries once (correct) but performs the three-strategy lookup 20 times — once per
BigFix row — for that username. This is purely wasted work for large inputs.

More critically: the loop does not skip already-matched usernames, only already-unmatched
ones. If the matching lookup result is non-deterministic (it is not currently, but would
be if strategy lookup dicts were ever mutated between iterations), this could cause
inconsistency.

**Fix:** Track all processed usernames, not just unmatched ones:

```python
seen_usernames: set[str] = set()

for row in bigfix_rows:
    username: str = row["user_name"]
    if username == "Wagga":
        continue
    if username in seen_usernames:
        continue

    seen_usernames.add(username)   # add here, before match attempt

    matched = (
        by_userId.get(username)
        or by_email_prefix.get(username)
        or by_entraid_prefix.get(username)
    )

    if not matched:
        unmatched.append(
            (row["computer_id"], username, "no_match", today)
        )
```

---

### WR-03: Silent Last-Write-Wins for Duplicate Email Prefix / Entra ID Prefix in Axonious

**File:** `src/bigfix_rolesync/ingest/identity_matcher.py:87-95`

**Issue:** The `by_email_prefix` and `by_entraid_prefix` dicts are built by stripping the
`@domain` portion. If two Axonious rows share the same local part but have different domains
(e.g., `john@company.com` and `john@contractor.com`), only the last one encountered in the
list wins — the earlier record is silently discarded from the lookup dict. This produces
incorrect matches: a BigFix username `john` will always resolve to whichever Axonious row
happened to appear last in the CSV, not necessarily the correct one.

No warning or error is emitted, so operators cannot detect this collision.

**Fix:** Detect and log collisions at dict-build time:

```python
by_email_prefix: dict[str, dict] = {}
for r in axonious_rows:
    if r.get("email"):
        prefix = r["email"].split("@")[0]
        if prefix in by_email_prefix:
            self._logger.warning(
                "Duplicate email prefix in Axonious data — later entry wins",
                extra={"ctx": {"prefix": prefix}},
            )
        by_email_prefix[prefix] = r
```

---

### WR-04: `_with_retry` May Silently Swallow the Last 5xx Error on Final Attempt

**File:** `src/bigfix_rolesync/ingest/bigfix_client.py:143-211`

**Issue:** On the last attempt (`attempt == max_attempts - 1`) for a 5xx `HTTPError`, the
code reaches `else: raise`. This is correct. However, the comment at lines 209-211 says
`# Should not be reached — loop always raises on last attempt` above a `if last_exc:
raise last_exc` guard. That guard is marked `# pragma: no cover`. This is correct but
misleading — there is no real bug here. The actual issue is different:

When `exc.response is None` (which can happen if `requests` raises `HTTPError` without an
attached response object, e.g., from some middleware or mock), the condition
`exc.response is not None and exc.response.status_code < 500` evaluates to `False`, so
the exception is treated as a retryable 5xx. This is a reasonable default, but it means
a 4xx error wrapped in an `HTTPError` with no `.response` will be retried three times
instead of failing fast, burning 3 seconds of delay for a client error that will never
resolve.

**Fix:** Log the ambiguous case when `exc.response is None`:

```python
except requests.HTTPError as exc:
    if exc.response is not None and exc.response.status_code < 500:
        raise  # 4xx — not transient
    if exc.response is None:
        self._logger.warning(
            "HTTPError with no response object — treating as transient",
            extra={"ctx": {"error": str(exc)}},
        )
    last_exc = exc
    ...
```

---

## Info

### IN-01: `config.template.json` Advertises `BIGFIX_DB_PATH` Override But `config.json` Path Is Not Validated

**File:** `config/config.template.json:3-6`

**Issue:** The template documents `BIGFIX_DB_PATH` as overriding `db_path`. The `db_path` field
is validated only for type (`str`) and presence — not for whether the path is writable or its
parent directory exists. An operator who sets `BIGFIX_DB_PATH=/nonexistent/dir/db.db` gets a
confusing `Database error: unable to open database` at runtime rather than a clear
`ConfigError` at startup.

**Fix:** Add a writability check to `ConfigValidator` (not `ConfigLoader`) for `db_path`.

---

### IN-02: `pyproject.toml` Has No `pytest-mock` Dependency Despite `unittest.mock` Usage in Tests

**File:** `pyproject.toml:28-31`

**Issue:** Tests use `unittest.mock` from the standard library (no third-party `pytest-mock`),
so this is not a missing dependency. However, the `dev` extras do not include a linter or
type checker (`mypy`, `ruff`). Several source files use `# type: ignore[...]` and
`# noqa: BLE001` suppression comments with no tool enforcing the annotations. This is an
observational note, not a blocker.

**Fix:** Add `mypy` and `ruff` (or equivalent) to `[project.optional-dependencies] dev` to
enforce the type hints and noqa suppressions that are already present in the code.

---

### IN-03: `handle_export_audit` Uses String Comparison for ISO 8601 Timestamps with Timezone Offsets

**File:** `src/bigfix_rolesync/__main__.py:307-309`

**Issue:** The `--since` filter compares stored `timestamp` column values against a bare date
string like `"2026-01-01"` using `timestamp >= ?`. The `audit_log` schema (not in scope, but
observed in test inserts) stores timestamps as `'2026-01-01T00:00:00+00:00'`. Lexicographic
string comparison works here only because ISO 8601 sorts correctly when timezone offsets are
consistent. If some rows have `+00:00` and others have `+01:00` (or no offset), comparisons
become incorrect. This is fragile but not a bug with the current schema constraints.

**Fix:** Cast to date in the SQL query rather than relying on string ordering:

```sql
AND DATE(timestamp) >= DATE(?)
```

---

_Reviewed: 2026-06-18T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
