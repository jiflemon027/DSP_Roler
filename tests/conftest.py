"""Shared pytest fixtures for BigFix-RoleSync tests."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Generator

import pytest

from bigfix_rolesync.db.schema import initialize_db


# ---------------------------------------------------------------------------
# Minimal valid config dict
# ---------------------------------------------------------------------------

VALID_CONFIG: dict = {
    "bigfix_api_url": "https://bigfix.example.com:52311/api",
    "bigfix_api_token": "supersecrettoken",
    "bigfix_timeout_sec": 30,
    "db_path": "data/rolesync.db",
    "log_level": "INFO",
    "log_dir": "logs",
    "dry_run": False,
    "axonious_csv_path": "data/axonious.csv",
    # Phase 2 additions (D-09): required but NOT sensitive.
    # bigfix_api_username is the plain Windows service account name.
    # ssl_verify controls SSL certificate validation for the BigFix REST API.
    "ssl_verify": True,
    "bigfix_api_username": "svc_bigfix_rolesync",
}


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Yield a temporary directory that is deleted after the test."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        yield Path(d)


@pytest.fixture
def temp_db_path(temp_dir: Path) -> Path:
    """Return a path to an initialised SQLite database inside temp_dir."""
    db = temp_dir / "rolesync.db"
    initialize_db(db)
    return db


@pytest.fixture
def temp_config_dict(temp_db_path: Path, temp_dir: Path) -> dict:
    """Return a complete valid config dict pointing at temp paths."""
    cfg = VALID_CONFIG.copy()
    cfg["db_path"] = str(temp_db_path)
    cfg["log_dir"] = str(temp_dir / "logs")
    return cfg


@pytest.fixture
def temp_config_file(temp_config_dict: dict, temp_dir: Path) -> Path:
    """Write a valid config.json to a temp directory and return the path."""
    cfg_path = temp_dir / "config.json"
    cfg_path.write_text(json.dumps(temp_config_dict), encoding="utf-8")
    return cfg_path


@pytest.fixture
def temp_log_dir(temp_dir: Path) -> Path:
    """Return a temporary log directory (created)."""
    log_dir = temp_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


@pytest.fixture
def temp_csv_file(temp_dir: Path) -> Path:
    """Create a minimal Axonious CSV file and return its path."""
    csv_path = temp_dir / "axonious.csv"
    csv_path.write_text(
        "email,firstName,lastName,title,department,adGroups,userId,entraid\n"
        "alice@example.com,Alice,Smith,Engineer,IT,GroupA|GroupB,jsmith,e001\n",
        encoding="utf-8",
    )
    return csv_path


# ---------------------------------------------------------------------------
# Phase 2: Data Ingestion fixtures
# ---------------------------------------------------------------------------

# BESAPI XML with two Tuple elements:
#   computer_id 11111 → "jsmith|bjones" (two users)
#   computer_id 22222 → "Wagga" (no real user — D-05 filter target)
SAMPLE_BESAPI_XML: str = """\
<BESAPI xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" \
xsi:noNamespaceSchemaLocation="BESAPI.xsd">
  <Query Resource="(((id of item 0 of it), ...) of ...)">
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
    <Evaluation>
      <Time>3.1ms</Time>
      <Plurality>Plural</Plurality>
    </Evaluation>
  </Query>
</BESAPI>"""


@pytest.fixture
def staging_conn():
    """Yield a fresh in-memory DuckDB connection, closed after test.

    Uses pytest.importorskip so the fixture collection does not fail if
    duckdb is not yet installed (Wave 1 stubs are skipped; duckdb is added
    to dependencies in plan 02-02).
    """
    duckdb = pytest.importorskip("duckdb")
    conn = duckdb.connect(":memory:")
    yield conn
    conn.close()


@pytest.fixture
def sample_besapi_xml() -> str:
    """Return a BESAPI XML string with two Tuple elements (jsmith|bjones + Wagga)."""
    return SAMPLE_BESAPI_XML


@pytest.fixture
def sample_axonious_csv(tmp_path: Path) -> Path:
    """Write a minimal Axonious CSV to tmp_path and return the Path.

    adGroups uses pipe delimiter (D-17).  Casing is preserved (D-11).
    userId is 'jsmith' so identity-match tests can resolve it.
    """
    csv_path = tmp_path / "axonious.csv"
    csv_path.write_text(
        "email,firstName,lastName,title,department,adGroups,userId,entraid\n"
        "jsmith@example.com,John,Smith,Engineer,IT,GroupA|GroupB,jsmith,jsmith@corp.onmicrosoft.com\n",
        encoding="utf-8",
    )
    return csv_path
