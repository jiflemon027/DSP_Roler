---
phase: 2
slug: data-ingestion
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-06-13
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.4+ (already installed from Phase 1) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `pytest tests/test_bigfix_client.py tests/test_axonious_parser.py tests/test_staging.py tests/test_identity_matcher.py -x` |
| **Full suite command** | `pytest --cov=bigfix_rolesync --cov-report=term-missing --cov-fail-under=90` |
| **Estimated runtime** | ~15 seconds (no network; all HTTP mocked) |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/test_{module_just_written}.py -x`
- **After every plan wave:** Run `pytest --cov=bigfix_rolesync --cov-fail-under=90`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** ~15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 02-bigfix-auth | 02-01 | 1 | FUN-01.1 | NFR-03.1 | Token not present in any log output | unit | `pytest tests/test_bigfix_client.py::test_auth_header tests/test_bigfix_client.py::test_token_not_logged -x` | ❌ W0 | ⬜ pending |
| 02-bigfix-parse | 02-01 | 1 | FUN-01.2 | — | N/A | unit | `pytest tests/test_bigfix_client.py::test_fetch_parses_tuples tests/test_bigfix_client.py::test_wagga_filtered -x` | ❌ W0 | ⬜ pending |
| 02-bigfix-retry | 02-01 | 1 | NFR-02.2 | — | Retry does not log credentials on each attempt | unit | `pytest tests/test_bigfix_client.py::test_retry_on_503 tests/test_bigfix_client.py::test_max_retries_raises -x` | ❌ W0 | ⬜ pending |
| 02-csv-parse | 02-02 | 1 | FUN-01.3 | — | N/A | unit | `pytest tests/test_axonious_parser.py::test_parse_valid_csv tests/test_axonious_parser.py::test_adgroups_split -x` | ❌ W0 | ⬜ pending |
| 02-csv-validate | 02-02 | 1 | FUN-01.4 | — | N/A | unit | `pytest tests/test_axonious_parser.py::test_skip_missing_email tests/test_axonious_parser.py::test_skip_missing_title -x` | ❌ W0 | ⬜ pending |
| 02-staging-ddl | 02-03 | 2 | FUN-01.5 | — | No credentials stored in DuckDB tables | unit | `pytest tests/test_staging.py::test_create_tables -x` | ❌ W0 | ⬜ pending |
| 02-staging-load | 02-03 | 2 | FUN-01.5 | — | N/A | unit | `pytest tests/test_staging.py::test_load_bigfix tests/test_staging.py::test_load_axonious -x` | ❌ W0 | ⬜ pending |
| 02-identity-match | 02-03 | 2 | FUN-01.5 / D-09-D-12 | — | N/A | unit | `pytest tests/test_identity_matcher.py::test_unmatched_persisted tests/test_identity_matcher.py::test_three_strategies -x` | ❌ W0 | ⬜ pending |
| 02-integration | 02-04 | 3 | FUN-01 (all) | NFR-03.1 | Token absent from DuckDB tables and log files | integration | `pytest tests/test_ingest_integration.py -x` | ❌ W0 | ⬜ pending |
| 02-handle-run | 02-04 | 3 | FUN-01 (all) | — | N/A | integration | `pytest tests/test_ingest_integration.py::test_handle_run_pipeline -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_bigfix_client.py` — stubs for FUN-01.1, FUN-01.2, NFR-02.2, NFR-03.1
- [ ] `tests/test_axonious_parser.py` — stubs for FUN-01.3, FUN-01.4
- [ ] `tests/test_staging.py` — stubs for FUN-01.5 (DDL, bulk load, indexes)
- [ ] `tests/test_identity_matcher.py` — stubs for D-09 through D-12 identity matching
- [ ] `tests/test_ingest_integration.py` — stubs for end-to-end ingest with fixtures
- [ ] `tests/conftest.py` — add fixtures: `staging_conn`, `sample_besapi_xml`, `sample_axonious_csv` (tmp_path)

*No framework install needed — pytest already configured in `pyproject.toml` from Phase 1.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| SSL certificate warning logged when `ssl_verify=False` | NFR-03 / D-06 | Requires self-signed cert environment | Set `ssl_verify: false` in config; confirm `WARNING: SSL verification disabled` appears in execution.log |
| BigFix API reachable with real credentials | FUN-01.1, FUN-01.2 | Requires live BigFix Root Server (dev/staging) | Run `python -m bigfix_rolesync validate`; confirm API query succeeds and row count > 0 logged |
| Axonious CSV with Windows-1252 encoding parsed without error | FUN-01.3 | Requires actual Windows-1252 file | Save CSV from Excel with default encoding; run ingest; confirm no UnicodeDecodeError in error.log |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
