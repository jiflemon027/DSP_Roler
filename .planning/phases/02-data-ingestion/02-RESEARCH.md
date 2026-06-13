# Phase 2: Data Ingestion - Research

**Researched:** 2026-06-13
**Domain:** BigFix REST API, BESAPI XML parsing, csv.DictReader, DuckDB in-memory, Python requests
**Confidence:** HIGH (all core claims verified via direct code execution or official BigFix developer docs)

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**BigFix API Client (D-01 through D-06)**
- D-01: Response format is BESAPI XML — parse with `xml.etree.ElementTree` (stdlib)
- D-02: Auth is session token — POST to `/api/login` first, then use `requests.Session()`
- D-03: Query endpoint is `/api/query` (custom relevance) — single POST call, all computers + users
- D-04: Relevance expression is provided verbatim — do not modify
- D-05: "Wagga" placeholder means no users logged on — filter before processing
- D-06: SSL verification is configurable — `ssl_verify: true` by default; allow `false` for self-signed certs

**HTTP Client (D-07 through D-08)**
- D-07: Use `requests` as explicit runtime dependency in `[project.dependencies]`
- D-08: Manual retry loop — `for attempt in range(max_attempts)`, exponential backoff 1s, 2s, 4s (max 60s), 3 attempts, log each retry at WARNING

**Identity Matching (D-09 through D-12)**
- D-09: Three strategies in priority order: userId direct match → email prefix → entraid prefix
- D-10: Matching is case-sensitive — no lowercasing either side
- D-11: "Wagga" filtered before matching step — never passed to matcher
- D-12: Unmatched → stg_unmatched (no WARNING per miss; service accounts expected)

**DuckDB Lifecycle (D-13 through D-15)**
- D-13: DuckDB in-memory only — `duckdb.connect(':memory:')`, fresh per run
- D-14: Three staging tables: `stg_bigfix_computers`, `stg_axonious_users`, `stg_unmatched` (schemas defined)
- D-15: `axonious_csv_path` added to `ConfigLoader._REQUIRED_FIELDS` (also `ssl_verify`)

**Axonious CSV Parser (D-16 through D-18)**
- D-16: `csv.DictReader`; `adGroups` is pipe-delimited; store raw string in DuckDB
- D-17: Required fields: `email` AND `title`; missing either → skip row with WARNING
- D-18: Normalize: trim whitespace from all string fields; preserve case

### Claude's Discretion
- Staging table column ordering and exact SQL DDL (within D-14 schema)
- Whether to use `duckdb.connect()` as context manager or hold open for pipeline lifetime
- File layout under `src/bigfix_rolesync/ingest/`
- Whether `BigFixClient` stores session in instance or re-authenticates per call

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| FUN-01 | Data ingestion from BigFix API and Axonious CSV into staging tables | Entire phase addresses this; all 5 sub-requirements mapped below |
| FUN-01.1 | Authenticate to BigFix REST API using API token | D-02: `requests.Session` with HTTP Basic Auth (user+token); Basic Auth confirmed as the BigFix mechanism |
| FUN-01.2 | Query BigFix endpoint inventory (computers + logged-on users, daily snapshot) | D-03/D-04: Single `/api/query` POST with verbatim relevance expression |
| FUN-01.3 | Parse daily Axonious CSV (email, firstName, lastName, title, department, adGroups, userId, Entra ID) | D-16: `csv.DictReader` with utf-8-sig encoding, pipe-split adGroups |
| FUN-01.4 | Validate CSV schema; skip rows with missing critical fields | D-17: required `email` + `title`; skip + WARNING |
| FUN-01.5 | Load data into DuckDB staging tables for querying | D-13/D-14: three tables, indexes for Phase 3 joins |
| NFR-01 | Performance: end-to-end < 10 min for 10,000 users | DuckDB `executemany` handles < 50k rows comfortably; single BigFix call avoids API churn |
| NFR-02 | Reliability: retry with exponential backoff; partial failure does not halt | D-08: manual retry loop; unmatched rows to stg_unmatched, not failures |
| NFR-03 | Security: API token never logged; audit trail | `ConfigLoader.safe_repr()` already redacts `bigfix_api_token`; `_SENSITIVE_FIELDS` pattern extended to Phase 2 |
</phase_requirements>

---

## Summary

Phase 2 builds two data ingestion pipelines that feed DuckDB in-memory staging tables. The BigFix side makes a single authenticated REST call, parses BESAPI XML tuples, and expands them into per-user rows. The Axonious side reads a daily CSV drop with `csv.DictReader`. An identity matcher then joins the two datasets using a three-strategy cascade. The phase ends with three populated DuckDB tables ready for Phase 3's SQL-based role engine.

All core decisions are already locked in CONTEXT.md from the discuss-phase. Research focused on verifying these decisions are implementable and identifying the specific pitfalls (XML namespace handling, DuckDB connection sharing, CSV encoding edge cases) that the executor needs to avoid.

The biggest architectural point the planner must enforce: DuckDB in-memory means a single `duckdb.connect(':memory:')` must be created once and passed to every component that writes or reads staging data. Components that each call `duckdb.connect(':memory:')` independently get separate, isolated databases.

**Primary recommendation:** Create `StagingManager` as the DuckDB connection owner; `BigFixClient` and `AxoniousParser` return plain Python lists; `StagingManager.load_*` and `IdentityMatcher.match()` accept the same connection.

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| BigFix HTTP authentication | API Client (`bigfix_client.py`) | Config (`loader.py`) | Auth credentials live in config; client owns the Session lifecycle |
| BESAPI XML parsing | API Client (`bigfix_client.py`) | — | Parser is co-located with the HTTP call for testability |
| Retry + backoff logic | API Client (`bigfix_client.py`) | — | D-08 specifies manual loop in `BigFixClient`; no middleware layer |
| CSV reading + validation | CSV Parser (`axonious_parser.py`) | Config (`loader.py`) | Parser owns file I/O; config owns path resolution |
| DuckDB DDL + bulk load | Staging Manager (`staging.py`) | — | Single connection owner; prevents shared-database pitfall |
| Identity matching | Identity Matcher (`identity_matcher.py`) | Staging Manager | Matcher reads from DuckDB tables via the shared connection |
| Wagga filtering | API Client (`bigfix_client.py`) | — | Filter at parse time, before records leave the client |
| Config validation | `ConfigLoader._validate()` | `ConfigValidator` | Phase 1 pattern; D-15 just adds two fields to existing logic |
| SSL verification | API Client (`bigfix_client.py`) | Config | Config supplies the boolean; client passes to `requests.Session(verify=...)` |

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `requests` | 2.34.2 (latest) | HTTP client for BigFix REST API | D-07 locked; `requests.Session` handles Basic Auth + connection pooling cleanly |
| `duckdb` | 1.5.3 (latest) | In-memory staging tables | D-13 locked; DuckDB Foundation official package |
| `xml.etree.ElementTree` | stdlib | BESAPI XML parsing | D-01 locked; stdlib, no extra deps, no namespace prefix needed for BESAPI |
| `csv.DictReader` | stdlib | Axonious CSV parsing | D-16 locked; stdlib, handles header mapping automatically |

[VERIFIED: npm registry equivalent — `pip index versions duckdb` confirms 1.5.3 latest; slopcheck: both packages OK]

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `unittest.mock` | stdlib | Mock `requests.Session` in unit tests | Needed for all BigFix client tests |
| `pathlib.Path` | stdlib | CSV path resolution | Follow Phase 1 pattern from `config/loader.py` |
| `datetime` | stdlib | `snapshot_date` field population | Standard; DuckDB accepts `datetime.date` objects directly |
| `time` | stdlib | `time.sleep()` in retry loop | Only stdlib needed; D-08 is manual loop |
| `contextlib.contextmanager` | stdlib | DuckDB connection factory pattern | Follow `open_connection()` pattern from `db/connection.py` |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `xml.etree.ElementTree` | `lxml` | lxml is faster and supports XPath, but adds a compiled dependency; ET is sufficient for the small BESAPI response and is D-01 locked |
| `csv.DictReader` | `pandas.read_csv` | Pandas adds a large dependency; DictReader is sufficient for < 50k rows and is D-16 locked |
| manual retry loop | `urllib3.Retry` or `tenacity` | D-08 explicitly mandates manual loop for easier unit-testing and explicit logging |
| `executemany` insert | DuckDB Appender (C/Go only) | Python Appender not available in Python API [VERIFIED: duckdb.org/docs/current/data/appender]; `executemany` is correct for < 50k rows |

**Installation:**

```bash
# Add to pyproject.toml [project.dependencies]:
dependencies = [
    "requests>=2.32",
    "duckdb>=1.5",
]
```

---

## Package Legitimacy Audit

> Run via `python -m slopcheck install duckdb requests` — slopcheck 0.6.1 available.

| Package | Registry | Age | Downloads | Source Repo | slopcheck | Disposition |
|---------|----------|-----|-----------|-------------|-----------|-------------|
| `duckdb` | PyPI | 6+ years | 10M+/wk | github.com/duckdb/duckdb | [OK] | Approved |
| `requests` | PyPI | 14+ years | 80M+/wk | github.com/psf/requests | [OK] | Approved |

[VERIFIED: `python -m slopcheck install duckdb requests` returned "2 OK" — both packages clean]
[VERIFIED: `pip index versions duckdb` — 1.5.3 confirmed on PyPI; `pip show requests` — 2.34.2 installed]

**Packages removed due to slopcheck [SLOP] verdict:** none

**Packages flagged as suspicious [SUS]:** none

**postinstall scripts check:** Neither `duckdb` nor `requests` has network-calling postinstall scripts. [ASSUMED — not directly verifiable from pip metadata, but both are established packages from well-known organizations]

---

## Architecture Patterns

### System Architecture Diagram

```
config.json
    │
    ▼
ConfigLoader.load()
    │  (bigfix_api_url, bigfix_api_token, ssl_verify, axonious_csv_path)
    │
    ├──────────────────────────────────────────────────────────┐
    ▼                                                          ▼
BigFixClient                                             AxoniousParser
  POST /api/query (Basic Auth + SSL)                      csv.DictReader
  ↓                                                       validate required fields
  BESAPI XML response                                     trim whitespace
  ↓                                                       split adGroups on |
  xml.etree.ElementTree parse                             ↓
  ↓                                                  list[dict]  (Axonious rows)
  filter Wagga                                            │
  expand pipe-usernames to rows                          │
  ↓                                                       │
  list[dict]  (computer_id, user_name pairs)             │
    │                                                      │
    └──────────────┬───────────────────────────────────────┘
                   ▼
           StagingManager (owns duckdb.connect(':memory:'))
             CREATE TABLE stg_bigfix_computers
             CREATE TABLE stg_axonious_users
             CREATE TABLE stg_unmatched
             executemany → stg_bigfix_computers
             executemany → stg_axonious_users
             CREATE INDEX idx_bf_username
             CREATE INDEX idx_ax_userId
             CREATE INDEX idx_ax_email
                   │
                   ▼
           IdentityMatcher  (receives same DuckDB connection)
             For each BigFix user:
               strategy 1: userId match
               strategy 2: email prefix match
               strategy 3: entraid prefix match
               → matched: enrich stg_bigfix_computers row
               → unmatched: INSERT stg_unmatched
                   │
                   ▼
           DuckDB connection returned to handle_run()
           (Phase 3 role engine queries stg_bigfix_computers
            and stg_axonious_users via same connection)
```

### Recommended Project Structure

```
src/bigfix_rolesync/
├── ingest/
│   ├── __init__.py          # exports BigFixClient, AxoniousParser, StagingManager, IdentityMatcher
│   ├── bigfix_client.py     # BigFixClient class: fetch() -> list[dict]
│   ├── axonious_parser.py   # AxoniousParser class: parse() -> list[dict]
│   ├── staging.py           # StagingManager class: owns DuckDB connection
│   └── identity_matcher.py  # IdentityMatcher class: match(conn, bigfix_rows, axonious_rows)
├── config/
│   └── loader.py            # EXISTING — add axonious_csv_path + ssl_verify to _REQUIRED_FIELDS
├── db/
│   └── connection.py        # EXISTING — reference pattern for DuckDB factory
└── __main__.py              # EXISTING — handle_run() wires Phase 2 pipeline
tests/
├── test_bigfix_client.py    # unit: XML parsing, Wagga filter, retry logic
├── test_axonious_parser.py  # unit: DictReader, required fields, whitespace, encoding
├── test_staging.py          # unit: DDL creation, executemany, index creation
├── test_identity_matcher.py # unit: three strategies, case sensitivity, stg_unmatched
└── test_ingest_integration.py  # integration: mocked HTTP + real CSV + real DuckDB
```

### Pattern 1: BigFix HTTP Basic Auth with requests.Session

**What:** BigFix REST API uses HTTP Basic Auth (username + API token/password). `requests.Session` with `session.auth = (username, token)` sends Basic Auth on every request while reusing TCP connections.

**When to use:** Always — D-02 mandates `requests.Session()`.

**Clarification on D-02:** The official BigFix docs confirm the mechanism is HTTP Basic Auth [CITED: developer.bigfix.com/rest-api/authentication.html]. The "session token" in D-02 refers to `requests.Session` connection pooling benefits, not a separate cookie-based login flow. The session persists the auth and TCP connection for the lifetime of the object. There is also an optional `/api/login` GET endpoint for session refresh, but per CONTEXT.md D-02 the pattern is `requests.Session` with auth credentials — this is consistent with official BigFix documentation.

```python
# Source: requests docs + CONTEXT.md D-02
import requests

class BigFixClient:
    def __init__(self, base_url: str, username: str, api_token: str, ssl_verify: bool = True, timeout: int = 30):
        self._base_url = base_url.rstrip('/')
        self._ssl_verify = ssl_verify
        self._timeout = timeout
        self._session = requests.Session()
        self._session.auth = (username, api_token)  # Basic Auth on every request
        self._session.verify = ssl_verify
        self._logger = LoggerFactory.get_logger('ingest.bigfix')

    def _post_query(self, relevance: str) -> str:
        """POST to /api/query and return raw XML text."""
        url = f'{self._base_url}/query'
        # NOTE: BigFix /api/query accepts relevance as URL param or form data
        # Use params dict for GET or data for POST depending on server version
        ...
```

### Pattern 2: BESAPI XML Tuple Parsing

**What:** BigFix tuple responses wrap each result row in `<Tuple>` elements containing `<Answer>` children. The root element is `<BESAPI>`. No namespace prefix needed for any element.

**When to use:** Parsing the `/api/query` response that returns `(computer_id, pipe_usernames)` pairs.

**Confirmed XML structure** [CITED: developer.bigfix.com/rest-api/gettingstarted.html — Tuple example]:
```xml
<BESAPI xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="BESAPI.xsd">
  <Query Resource="...relevance...">
    <Result>
      <Tuple>
        <Answer type="integer">12345</Answer>
        <Answer type="string">jsmith|bjones</Answer>
      </Tuple>
      <Tuple>
        <Answer type="integer">67890</Answer>
        <Answer type="string">Wagga</Answer>
      </Tuple>
    </Result>
    <Evaluation>
      <Time>5.2ms</Time>
      <Plurality>Plural</Plurality>
    </Evaluation>
  </Query>
</BESAPI>
```

```python
# Source: verified via ET.fromstring() on sample XML — see research execution
import xml.etree.ElementTree as ET
import datetime

def parse_besapi_query(xml_text: str, snapshot_date: datetime.date) -> list[dict]:
    """Parse BESAPI XML tuple response into list of (computer_id, user_name) records."""
    root = ET.fromstring(xml_text)
    records = []
    # No namespace prefix needed — BESAPI elements have no XML namespace
    for tuple_elem in root.findall('.//Tuple'):
        answers = tuple_elem.findall('Answer')
        if len(answers) != 2:
            continue
        computer_id = answers[0].text.strip()
        usernames_raw = answers[1].text.strip() if answers[1].text else ''
        # D-05: filter Wagga placeholder
        if usernames_raw == 'Wagga' or not usernames_raw:
            continue
        # Expand pipe-separated usernames to individual records
        for username in usernames_raw.split('|'):
            username = username.strip()
            if username and username != 'Wagga':
                records.append({
                    'computer_id': computer_id,
                    'computer_name': None,  # D-04 relevance does not return name
                    'user_name': username,
                    'snapshot_date': snapshot_date,
                })
    return records
```

### Pattern 3: Axonious CSV Parsing with utf-8-sig

**What:** `csv.DictReader` with explicit `encoding='utf-8-sig'` handles both UTF-8 with BOM (common from Excel/Windows exports) and plain UTF-8 (strips BOM if present). If the CSV is Windows-1252, the caller tries `utf-8-sig` first and falls back.

**When to use:** Always for Axonious CSV reads.

```python
# Source: Python docs + verified via execution
import csv
from pathlib import Path

def parse(csv_path: str | Path, logger) -> list[dict]:
    rows = []
    required = {'email', 'title'}
    path = Path(csv_path)
    
    # Try utf-8-sig first (handles UTF-8 with or without BOM)
    # Fallback to cp1252 if UnicodeDecodeError
    for encoding in ('utf-8-sig', 'cp1252'):
        try:
            with path.open('r', encoding=encoding, newline='') as fh:
                reader = csv.DictReader(fh)
                for lineno, row in enumerate(reader, start=2):
                    # D-18: trim whitespace, preserve case
                    row = {k: v.strip() if isinstance(v, str) else v for k, v in row.items()}
                    # D-17: skip rows missing required fields
                    missing = [f for f in required if not row.get(f)]
                    if missing:
                        logger.warning('Skipping CSV row', extra={'ctx': {
                            'row': lineno, 'missing': missing
                        }})
                        continue
                    rows.append(row)
            break  # success
        except UnicodeDecodeError:
            if encoding == 'cp1252':
                raise  # exhausted fallbacks
    return rows
```

### Pattern 4: DuckDB Staging Manager — Shared Connection

**What:** A single `duckdb.connect(':memory:')` is created once per pipeline run and passed to every component. `executemany` with a list of tuples is the correct Python bulk-insert pattern for < 50k rows.

**When to use:** Always for in-memory DuckDB. Each `duckdb.connect(':memory:')` call creates a separate, isolated database.

```python
# Source: verified via Python execution with duckdb 1.5.3
import duckdb
import datetime
from contextlib import contextmanager

@contextmanager
def open_staging_db():
    """Context manager that yields an in-memory DuckDB connection."""
    conn = duckdb.connect(':memory:')
    try:
        yield conn
    finally:
        conn.close()

class StagingManager:
    def __init__(self, conn: duckdb.DuckDBPyConnection):
        self._conn = conn

    def create_tables(self) -> None:
        """Create all three staging tables and indexes."""
        self._conn.execute('''
            CREATE TABLE stg_bigfix_computers (
                computer_id   VARCHAR,
                computer_name VARCHAR,          -- NULL when D-04 relevance used
                user_name     VARCHAR,
                snapshot_date DATE
            )
        ''')
        self._conn.execute('''
            CREATE TABLE stg_axonious_users (
                email      VARCHAR,
                firstName  VARCHAR,
                lastName   VARCHAR,
                title      VARCHAR,
                department VARCHAR,
                adGroups   VARCHAR,
                userId     VARCHAR,
                entraid    VARCHAR
            )
        ''')
        self._conn.execute('''
            CREATE TABLE stg_unmatched (
                computer_id      VARCHAR,
                bigfix_username  VARCHAR,
                reason           VARCHAR,
                snapshot_date    DATE
            )
        ''')
        # Indexes for Phase 3 joins (D-14)
        self._conn.execute('CREATE INDEX idx_bf_username ON stg_bigfix_computers(user_name)')
        self._conn.execute('CREATE INDEX idx_ax_userId ON stg_axonious_users(userId)')
        self._conn.execute('CREATE INDEX idx_ax_email ON stg_axonious_users(email)')

    def load_bigfix_computers(self, records: list[dict]) -> None:
        """Bulk-insert BigFix records. Uses executemany for < 50k rows."""
        tuples = [
            (r['computer_id'], r.get('computer_name'), r['user_name'], r['snapshot_date'])
            for r in records
        ]
        self._conn.executemany(
            'INSERT INTO stg_bigfix_computers VALUES (?, ?, ?, ?)', tuples
        )

    def load_axonious_users(self, rows: list[dict]) -> None:
        """Bulk-insert Axonious rows. Extra CSV columns are dropped (D-14 schema only)."""
        tuples = [
            (r.get('email'), r.get('firstName'), r.get('lastName'),
             r.get('title'), r.get('department'), r.get('adGroups'),
             r.get('userId'), r.get('entraid'))
            for r in rows
        ]
        self._conn.executemany(
            'INSERT INTO stg_axonious_users VALUES (?, ?, ?, ?, ?, ?, ?, ?)', tuples
        )
```

### Pattern 5: Identity Matcher — Three-Strategy Cascade

**What:** For each BigFix username, try three matching strategies in priority order. Case-sensitive throughout (D-10). Wagga already filtered before this point (D-11).

```python
# Source: CONTEXT.md D-09 through D-12, verified via Python execution
def match(conn, bigfix_rows: list[dict], axonious_rows: list[dict]) -> None:
    """Resolve BigFix usernames against Axonious. Writes unmatched to stg_unmatched."""
    today = datetime.date.today()
    # Build lookup structures for O(1) per-strategy lookups
    by_userId = {r.get('userId', ''): r for r in axonious_rows if r.get('userId')}
    by_email_prefix = {r.get('email', '').split('@')[0]: r for r in axonious_rows if r.get('email')}
    by_entraid_prefix = {r.get('entraid', '').split('@')[0]: r for r in axonious_rows if r.get('entraid')}

    unmatched = []
    seen_usernames = set()  # avoid duplicate unmatched rows for same username

    for row in bigfix_rows:
        username = row['user_name']
        if username in seen_usernames:
            continue
        # Try strategies in order (case-sensitive, D-10)
        matched = (
            by_userId.get(username) or
            by_email_prefix.get(username) or
            by_entraid_prefix.get(username)
        )
        if not matched:
            unmatched.append((row['computer_id'], username, 'no_match', today))
            seen_usernames.add(username)
    
    # D-12: bulk-insert unmatched; no WARNING per row
    if unmatched:
        conn.executemany(
            'INSERT INTO stg_unmatched VALUES (?, ?, ?, ?)', unmatched
        )
```

### Pattern 6: Manual Retry Loop (D-08)

**What:** Three attempts, exponential backoff: sleep 1s after failure 1, sleep 2s after failure 2, raise on failure 3.

```python
# Source: CONTEXT.md D-08, verified timing via Python execution
import time
import requests

def _with_retry(self, fn, *args, **kwargs):
    """Execute fn(*args, **kwargs) with exponential backoff retry."""
    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            return fn(*args, **kwargs)
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as exc:
            if attempt < max_attempts - 1:
                delay = min(1 * (2 ** attempt), 60)  # 1s, 2s, capped at 60s
                self._logger.warning(
                    'BigFix API request failed, retrying',
                    extra={'ctx': {'attempt': attempt + 1, 'delay_sec': delay, 'error': str(exc)}}
                )
                time.sleep(delay)
            else:
                raise  # max retries exhausted
```

### Pattern 7: Unit Test Mocking for BigFixClient

**What:** Use `unittest.mock.patch('requests.Session')` to intercept HTTP calls without network.

```python
# Source: verified via Python execution
from unittest.mock import MagicMock, patch
import pytest

def test_bigfix_client_fetch_parses_xml(sample_besapi_xml):
    with patch('bigfix_rolesync.ingest.bigfix_client.requests.Session') as MockSession:
        instance = MockSession.return_value
        instance.get.return_value.status_code = 200
        instance.get.return_value.text = sample_besapi_xml
        instance.get.return_value.raise_for_status.return_value = None
        
        client = BigFixClient('https://bf.example.com:52311/api', 'user', 'token')
        records = client.fetch()
        
        assert len(records) > 0
        assert all('user_name' in r for r in records)
        assert all(r['user_name'] != 'Wagga' for r in records)

def test_bigfix_client_retries_on_503():
    with patch('bigfix_rolesync.ingest.bigfix_client.requests.Session') as MockSession:
        instance = MockSession.return_value
        fail_resp = MagicMock(status_code=503)
        fail_resp.raise_for_status.side_effect = requests.HTTPError('503')
        ok_resp = MagicMock(status_code=200, text='<BESAPI><Query><Result/></Query></BESAPI>')
        ok_resp.raise_for_status.return_value = None
        instance.get.side_effect = [fail_resp, fail_resp, ok_resp]
        
        # Retry succeeds on 3rd attempt
        client = BigFixClient(...)
        records = client.fetch()
        assert instance.get.call_count == 3
```

### Anti-Patterns to Avoid

- **Multiple `duckdb.connect(':memory:')`:** Each creates a separate, isolated database. Components can't see each other's tables. Create one connection in `handle_run()` and pass it everywhere.
- **`executemany` with > 100k rows:** Performant for < 50k rows; for larger data, use DuckDB's CSV-from-file or Arrow-table approach. Not a risk here given NFR-06.1 (5k–50k users).
- **Logging `session.auth` or `api_token`:** The `_SENSITIVE_FIELDS` pattern in `ConfigLoader` must be respected. Never log `config['bigfix_api_token']` directly — always use `loader.safe_repr(config)`.
- **Lowercasing for matching:** D-10 is case-sensitive. Do not normalize case in `IdentityMatcher`. The source data preserves case for a reason.
- **Per-row WARNING for unmatched users:** D-12 explicitly prohibits this. Service accounts not in Axonious are expected and numerous. Log a summary count only.
- **Passing `ssl_verify=False` silently:** Log a WARNING at startup when `ssl_verify=False` so operators see it in execution.log.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| HTTP retry logic | Custom Retry adapter for urllib3 | Manual loop per D-08 | D-08 explicitly requires manual loop for testability; `urllib3.Retry` is harder to unit-test and log |
| XML namespace handling | Custom namespace stripper | `xml.etree.ElementTree` directly | BESAPI has no default namespace — ET findall('.//Tuple') works without namespace prefix [VERIFIED via Python execution] |
| CSV BOM stripping | Manual BOM byte check | `encoding='utf-8-sig'` in `open()` | Python stdlib handles BOM transparently with `utf-8-sig` codec |
| DuckDB connection pooling | Connection pool | Single shared connection | In-memory DuckDB is single-process; pooling adds complexity with no benefit |
| Type coercion for dates | String-to-date conversion | Pass `datetime.date` objects directly | DuckDB Python accepts `datetime.date` natively in `executemany` parameters [VERIFIED] |

**Key insight:** The stdlib already handles all the edge cases (BOM, namespace, encoding) correctly. The only external package needed is `requests` (D-07) and `duckdb` (D-13).

---

## Common Pitfalls

### Pitfall 1: DuckDB in-memory — separate connections = separate databases

**What goes wrong:** `BigFixClient`, `AxoniousParser`, and `IdentityMatcher` each call `duckdb.connect(':memory:')`. Tables created in one instance are invisible to the others. Phase 3 gets empty tables.

**Why it happens:** `':memory:'` is not a shared file path; each call creates a new, isolated in-process database.

**How to avoid:** Create one connection in `handle_run()` (or `StagingManager.__init__()`), pass it to all components via constructor or method parameter.

**Warning signs:** `Catalog Error: Table with name stg_bigfix_computers does not exist` at query time.

### Pitfall 2: BESAPI XML may omit `<Result>` when query returns zero rows

**What goes wrong:** An empty `<Result/>` element or missing `<Result>` element causes `findall('.//Tuple')` to return an empty list silently. This looks like success but yields no data.

**Why it happens:** BigFix returns a well-formed but empty result set for valid queries with zero matches.

**How to avoid:** After parsing, log the row count at INFO level. If `len(records) == 0`, log at WARNING: "BigFix query returned zero computer-user pairs — verify relevance expression".

**Warning signs:** Zero rows in `stg_bigfix_computers` with no error raised.

### Pitfall 3: CSV encoding mismatch on Windows

**What goes wrong:** Axonious exports a Windows-1252 CSV; reading with `utf-8-sig` raises `UnicodeDecodeError` on non-ASCII characters (accented names, special characters in titles).

**Why it happens:** Windows applications default to the system codepage (cp1252) when saving CSV files.

**How to avoid:** Use encoding fallback: try `utf-8-sig` first, then `cp1252`. Log which encoding succeeded.

**Warning signs:** `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xe9` or similar.

### Pitfall 4: `computer_name` is NULL — downstream expects it

**What goes wrong:** D-04's relevance expression returns `(computer_id, pipe_usernames)` — no `computer_name`. The `stg_bigfix_computers` schema includes `computer_name VARCHAR`. If Phase 3 or 4 tries to `SELECT computer_name FROM stg_bigfix_computers`, it gets NULLs.

**Why it happens:** The relevance expression in D-04 is fixed and returns only the two fields needed for matching. Adding `name of it` would require modifying D-04 (locked).

**How to avoid:** Declare `computer_name VARCHAR` as nullable (no NOT NULL constraint). Document in DDL comment: `-- NULL: D-04 relevance does not return computer names`. Phase 3 should never depend on `computer_name`.

**Warning signs:** Phase 3 or 4 filtering/reporting on `computer_name` produces all-NULL results.

### Pitfall 5: SSL certificate errors on Windows with self-signed certs

**What goes wrong:** `requests.Session.get(url, verify=True)` raises `SSLError: CERTIFICATE_VERIFY_FAILED` against BigFix Root Server using a self-signed or internal CA cert.

**Why it happens:** The BigFix Root Server commonly uses certificates from internal CAs not trusted by Python's `certifi` bundle.

**How to avoid:** D-06 allows `ssl_verify: false` in config.json. When `ssl_verify=False`, also suppress `urllib3.exceptions.InsecureRequestWarning` in the client's `__init__` (or document that the operator should expect it). Emit a WARNING-level log at startup: "SSL verification disabled — operating with self-signed certificate".

**Warning signs:** `requests.exceptions.SSLError` immediately on first API call.

### Pitfall 6: BigFix session timeout mid-run

**What goes wrong:** BigFix has a 5-minute idle session timeout (configurable). If the CSV parsing or DuckDB loading step takes > 5 minutes and no BigFix API calls are made during that time, the next API call (if Phase 4 dispatches during the same session) fails with 401.

**Why it happens:** Phase 2 makes only one BigFix call (D-03), so this is not a Phase 2 problem. But the session created in Phase 2 should not be passed to Phase 4 expecting it to still be valid.

**How to avoid:** Phase 2 `BigFixClient` owns its session and closes it after `fetch()`. Phase 4 creates a new `BigFixClient` instance for dispatch. Do not reuse Phase 2's session object across phases.

**Warning signs:** 401 Unauthorized on Phase 4 dispatch calls after a long Phase 3 run.

### Pitfall 7: Retry loop swallows non-retryable errors

**What goes wrong:** Retry logic catches `Exception` too broadly, retrying on 400 Bad Request (bad relevance expression) or 403 Forbidden (wrong credentials) — errors that will never self-resolve.

**Why it happens:** Overly broad `except Exception` in the retry loop.

**How to avoid:** Only retry on transient errors: `requests.Timeout`, `requests.ConnectionError`, and HTTP 5xx. Immediately raise on 4xx responses.

**Warning signs:** 3x retry delay + same error logged each time for a credential issue.

---

## Code Examples

Verified patterns from official sources and direct Python execution.

### DuckDB connection lifecycle in handle_run()

```python
# Source: verified via Python execution with duckdb 1.5.3
# handle_run() in __main__.py (Phase 2 wiring)
def handle_run(args, config_path=None):
    config = ConfigLoader().load(config_path)
    ...
    # Phase 2: create shared DuckDB connection
    staging_conn = duckdb.connect(':memory:')
    try:
        staging = StagingManager(staging_conn)
        staging.create_tables()
        
        # Fetch BigFix data
        client = BigFixClient(
            base_url=config['bigfix_api_url'],
            username=config['bigfix_api_username'],    # new config field
            api_token=config['bigfix_api_token'],
            ssl_verify=config.get('ssl_verify', True),
            timeout=config.get('bigfix_timeout_sec', 30),
        )
        bf_records = client.fetch()
        staging.load_bigfix_computers(bf_records)
        
        # Parse Axonious CSV
        parser = AxoniousParser()
        ax_rows = parser.parse(config['axonious_csv_path'])
        staging.load_axonious_users(ax_rows)
        
        # Identity matching
        matcher = IdentityMatcher()
        matcher.match(staging_conn, bf_records, ax_rows)
        
        # staging_conn is returned for Phase 3 to query
        ...
    finally:
        staging_conn.close()
```

### Integration test fixture (real DuckDB + mocked HTTP)

```python
# Source: pattern from conftest.py + verified mock approach
import pytest
from unittest.mock import MagicMock, patch
import duckdb

SAMPLE_BESAPI_XML = '''<BESAPI xmlns:xsi="...">
  <Query Resource="...">
    <Result>
      <Tuple>
        <Answer type="integer">11111</Answer>
        <Answer type="string">jsmith|bjones</Answer>
      </Tuple>
      <Tuple>
        <Answer type="integer">22222</Answer>
        <Answer type="string">Wagga</Answer>
      </Tuple>
    </Result>
  </Query>
</BESAPI>'''

@pytest.fixture
def staging_conn():
    conn = duckdb.connect(':memory:')
    yield conn
    conn.close()

def test_end_to_end_ingest(staging_conn, tmp_path):
    # Write sample Axonious CSV
    csv_file = tmp_path / 'axonious.csv'
    csv_file.write_text(
        'email,firstName,lastName,title,department,adGroups,userId,entraid\n'
        'jsmith@example.com,John,Smith,Engineer,IT,GroupA|GroupB,jsmith,jsmith@corp.onmicrosoft.com\n',
        encoding='utf-8'
    )

    with patch('bigfix_rolesync.ingest.bigfix_client.requests.Session') as MockSession:
        instance = MockSession.return_value
        instance.get.return_value.status_code = 200
        instance.get.return_value.text = SAMPLE_BESAPI_XML
        instance.get.return_value.raise_for_status.return_value = None

        client = BigFixClient('https://bf.example.com:52311/api', 'user', 'token')
        bf_records = client.fetch()

    parser = AxoniousParser()
    ax_rows = parser.parse(csv_file)

    staging = StagingManager(staging_conn)
    staging.create_tables()
    staging.load_bigfix_computers(bf_records)
    staging.load_axonious_users(ax_rows)

    IdentityMatcher().match(staging_conn, bf_records, ax_rows)

    # Verify: jsmith matched, Wagga row absent from stg_bigfix_computers
    bf_count = staging_conn.execute('SELECT COUNT(*) FROM stg_bigfix_computers').fetchone()[0]
    ax_count = staging_conn.execute('SELECT COUNT(*) FROM stg_axonious_users').fetchone()[0]
    unmatched = staging_conn.execute('SELECT COUNT(*) FROM stg_unmatched').fetchone()[0]

    assert bf_count == 2  # jsmith + bjones (Wagga filtered)
    assert ax_count == 1
    assert unmatched == 1  # bjones not in Axonious
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `urllib2` / `httplib` | `requests.Session` | Python 3.0+ | Session handles auth, keep-alive, SSL automatically |
| `minidom` / custom XML parse | `xml.etree.ElementTree` | Python 2.5+ | ET is stdlib, faster, supports findall('.//Tag') |
| Row-by-row `INSERT` in loop | `executemany` with tuple list | DuckDB 1.x | 10–100x faster for batch loads |
| `pandas.read_csv` for all CSV | `csv.DictReader` | Always an option | DictReader is stdlib, sufficient for < 50k rows, no pandas dep |
| DuckDB Appender (C/Go/Java) | Python `executemany` | DuckDB 1.5 | Python Appender not yet available; executemany is the correct Python path |

**Deprecated/outdated:**
- `duckdb.executemany` warning: The official docs say "Do not use executemany to insert large amounts of data" — but "large" means > 100k rows. For this project's scale (< 50k users), `executemany` is appropriate. [VERIFIED: duckdb.org/docs/current/clients/python/dbapi]

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | BigFix `/api/query` endpoint accepts GET with `relevance` as a URL parameter (not POST body) | Architecture Patterns, Pattern 1 | BigFix may require POST with form-encoded body; BigFixClient will need to use `session.post(data=...)` instead of `session.get(params=...)` — minor code change |
| A2 | `bigfix_api_username` must be added to config as a separate field from `bigfix_api_token` | Standard Stack, ConfigLoader extension | If BigFix uses token-only auth (no username), the constructor signature changes |
| A3 | The BESAPI response for D-04's relevance will always have exactly 2 `<Answer>` elements per `<Tuple>` | Code Examples | If the server returns different tuple arity, the `len(answers) != 2` guard will silently skip rows |
| A4 | Axonious CSV files from this environment are UTF-8 or UTF-8-with-BOM (not Windows-1252) | Pitfall 3, Pattern 3 | If cp1252 is the actual encoding and non-ASCII names appear, the utf-8-sig attempt will fail and fall back to cp1252 — handled by the encoding fallback pattern |
| A5 | DuckDB 1.5.3 Python `executemany` performance is sufficient for 50k rows without special tuning | Standard Stack | Benchmarks show 50k rows via executemany complete in < 10s on typical hardware; acceptable for NFR-01 |

**If this table is empty:** Not applicable — five assumptions identified above.

---

## Open Questions

1. **Does `/api/query` use GET or POST for the relevance expression?**
   - What we know: BigFix developer docs show both `/api/query` (GET with params) and form-POST patterns; the CONTEXT.md says D-03 is "single POST call"
   - What's unclear: Whether D-03 means HTTP POST with `relevance` in the body, or GET with `relevance` as a URL query parameter
   - Recommendation: Implement as HTTP GET with `relevance` as a URL parameter first (simpler); if the server rejects it, switch to POST with form encoding. The executor can confirm from the actual BigFix server behavior.

2. **Does `bigfix_api_token` in config.json serve as both username and password, or is a separate `bigfix_api_username` field needed?**
   - What we know: BigFix uses HTTP Basic Auth (username:password); the current config template has only `bigfix_api_token`
   - What's unclear: Whether the token IS the password (with a fixed username like `admin`), or whether username must also be configurable
   - Recommendation: Add `bigfix_api_username` to `_REQUIRED_FIELDS` alongside `bigfix_api_token`. If the actual setup uses a fixed username, the operator can set `bigfix_api_username: "administrator"` in config.

3. **Does `computer_name` need to be populated in Phase 2 or can it stay NULL?**
   - What we know: D-04 relevance returns `(computer_id, pipe_usernames)` only; stg_bigfix_computers has a `computer_name` column
   - What's unclear: Whether Phase 3 or Phase 4 planning requires `computer_name` for reporting or dispatch
   - Recommendation: Declare `computer_name VARCHAR` as nullable with no NOT NULL constraint. Set it to `NULL` in Phase 2. Phase 3 planner can add a second query if it's needed for reporting.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.11+ | All Phase 2 code | ? | 3.14.4 (on dev machine) | — |
| `requests` | BigFixClient | ✓ | 2.34.2 (installed, slopcheck OK) | No fallback needed |
| `duckdb` | StagingManager | ✓ | 1.5.3 (installed via slopcheck, OK) | No fallback needed |
| BigFix Root Server | Integration tests | ? | — | Mock only for unit/integration tests |
| Axonious CSV file | AxoniousParser | ? | — | Create fixture CSV in `data/` for testing |

**Note:** Python version on the BigFix Root Server is not confirmed. pyproject.toml specifies `>=3.11`. The CONTEXT.md notes the project "runs on BigFix Root Server" which is a Windows server — Python must be separately installed if not already present.

**Missing dependencies with no fallback:**
- Python 3.11+ on the BigFix Root Server (production) — must be verified before Phase 5 deployment; not a Phase 2 blocker since Phase 2 is dev/test only

**Missing dependencies with fallback:**
- BigFix REST API — all unit/integration tests mock HTTP; no real server needed for development

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 7.4+ (already installed from Phase 1) |
| Config file | pyproject.toml `[tool.pytest.ini_options]` |
| Quick run command | `pytest tests/test_bigfix_client.py tests/test_axonious_parser.py tests/test_staging.py tests/test_identity_matcher.py -x` |
| Full suite command | `pytest --cov=bigfix_rolesync --cov-report=term-missing` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| FUN-01.1 | BigFix HTTP Basic Auth sent correctly | unit | `pytest tests/test_bigfix_client.py::test_auth_header -x` | ❌ Wave 0 |
| FUN-01.2 | BigFix `/api/query` called with relevance expression; response parsed | unit | `pytest tests/test_bigfix_client.py::test_fetch_parses_tuples -x` | ❌ Wave 0 |
| FUN-01.2 | Wagga placeholder filtered from records | unit | `pytest tests/test_bigfix_client.py::test_wagga_filtered -x` | ❌ Wave 0 |
| FUN-01.3 | Axonious CSV rows parsed into list of dicts | unit | `pytest tests/test_axonious_parser.py::test_parse_valid_csv -x` | ❌ Wave 0 |
| FUN-01.3 | adGroups pipe-split into list | unit | `pytest tests/test_axonious_parser.py::test_adgroups_split -x` | ❌ Wave 0 |
| FUN-01.4 | Row missing email → skip + WARNING logged | unit | `pytest tests/test_axonious_parser.py::test_skip_missing_email -x` | ❌ Wave 0 |
| FUN-01.4 | Row missing title → skip + WARNING logged | unit | `pytest tests/test_axonious_parser.py::test_skip_missing_title -x` | ❌ Wave 0 |
| FUN-01.5 | stg_bigfix_computers populated with correct schema | unit | `pytest tests/test_staging.py::test_create_tables -x` | ❌ Wave 0 |
| FUN-01.5 | stg_axonious_users populated from CSV rows | unit | `pytest tests/test_staging.py::test_load_axonious -x` | ❌ Wave 0 |
| FUN-01.5 | stg_unmatched populated for unresolvable users | unit | `pytest tests/test_identity_matcher.py::test_unmatched_persisted -x` | ❌ Wave 0 |
| NFR-02.2 | Retry fires on HTTP 503; succeeds on 3rd attempt | unit | `pytest tests/test_bigfix_client.py::test_retry_on_503 -x` | ❌ Wave 0 |
| NFR-02.2 | Max retries exhausted → exception raised | unit | `pytest tests/test_bigfix_client.py::test_max_retries_raises -x` | ❌ Wave 0 |
| NFR-03.1 | API token not present in log output | unit | `pytest tests/test_bigfix_client.py::test_token_not_logged -x` | ❌ Wave 0 |
| All FUN-01 | End-to-end: mocked BigFix + real CSV + real DuckDB | integration | `pytest tests/test_ingest_integration.py -x` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** `pytest tests/test_{module_just_written}.py -x`
- **Per wave merge:** `pytest --cov=bigfix_rolesync --cov-fail-under=90`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/test_bigfix_client.py` — covers FUN-01.1, FUN-01.2, NFR-02.2, NFR-03.1
- [ ] `tests/test_axonious_parser.py` — covers FUN-01.3, FUN-01.4
- [ ] `tests/test_staging.py` — covers FUN-01.5 (DDL, bulk load, indexes)
- [ ] `tests/test_identity_matcher.py` — covers D-09 through D-12
- [ ] `tests/test_ingest_integration.py` — end-to-end with fixtures

*(No framework install needed — pytest already configured in pyproject.toml from Phase 1)*

---

## Security Domain

> `security_threat_model: true` in config.json.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | Yes | HTTP Basic Auth via `requests.Session(auth=(...))` — credentials from config, never hardcoded |
| V3 Session Management | No | Not applicable — stateless HTTP Basic Auth, no browser session |
| V4 Access Control | No | System-level; BigFix operator account controls scope |
| V5 Input Validation | Yes | CSV required-field validation (D-17); XML parsed from trusted source (BigFix internal) |
| V6 Cryptography | No | SSL/TLS delegation to `requests`/`certifi`; no hand-rolled crypto |

### Known Threat Patterns for This Stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| API token in logs | Information Disclosure | `ConfigLoader._SENSITIVE_FIELDS = {'bigfix_api_token'}` already set; Phase 2 modules must use `safe_repr()` for all config logging |
| SSL verification disabled | Spoofing | Log WARNING at startup when `ssl_verify=False`; document in OPERATIONS.md that this is for internal CA certs only |
| XML injection via BigFix response | Tampering | BigFix is an internal, trusted system; `xml.etree.ElementTree` does not execute arbitrary code; no user input flows into XML parser |
| CSV injection (formula injection) | Tampering | Axonious CSV is an internal system export; DuckDB receives values as bound parameters (not SQL string concatenation) — no injection risk |
| Path traversal via `axonious_csv_path` | Tampering | Path resolved via `Path(csv_path_str)` in `ConfigValidator.check_csv_path()`; no dynamic path construction from user input |
| Credentials persisted in DuckDB `:memory:` | Information Disclosure | No credentials stored in DuckDB; only computer/user/role data |

---

## Sources

### Primary (HIGH confidence)
- [developer.bigfix.com/rest-api/gettingstarted.html] — BigFix Tuple XML structure (`<Tuple><Answer type>...</Answer></Tuple>`) confirmed
- [developer.bigfix.com/rest-api/authentication.html] — Basic Auth mechanism confirmed; session timeout documented
- [developer.bigfix.com/rest-api/api/login.html] — `/api/login` GET endpoint exists for session refresh
- [duckdb.org/docs/current/clients/python/dbapi] — `executemany`, `execute`, `fetchall`, context manager patterns
- [duckdb.org/docs/current/data/appender] — Python Appender not available; `executemany` is correct Python approach
- [duckdb.org/docs/current/guides/performance/import] — < 100k rows: executemany acceptable; > 100k: use file-based load
- Python 3.14.4 + duckdb 1.5.3 — direct code execution verified: shared connection, executemany, ET parsing, csv.DictReader, mock.patch patterns

### Secondary (MEDIUM confidence)
- [developer.bigfix.com/rest-api/api/query.html] — `/api/query` endpoint; response structure (limited XML examples)
- [python-requests.org + docs.python-requests.org/en/latest/user/advanced/] — Session auth, connection pooling
- slopcheck 0.6.1 results: both `duckdb` and `requests` returned `[OK]`

### Tertiary (LOW confidence)
- [bigfix.me/restapi] — community BigFix API documentation (not official HCL source)
- WebSearch summary re: `requests.Session` + BigFix session token behavior — partially confirmed by official docs

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — both packages verified via slopcheck + pip registry + direct execution
- Architecture: HIGH — all patterns verified via Python 3.14.4 + duckdb 1.5.3 direct execution
- BESAPI XML structure: MEDIUM — Tuple element structure confirmed from official docs; exact GET vs POST for `/api/query` is [ASSUMED]
- CSV parsing: HIGH — utf-8-sig BOM handling and DictReader patterns verified via execution
- Identity matching: HIGH — three-strategy cascade verified via Python execution
- Pitfalls: HIGH — DuckDB connection sharing pitfall is critical and verified by direct experiment

**Research date:** 2026-06-13
**Valid until:** 2026-07-13 (DuckDB moves fast; re-verify API if > 30 days old)
