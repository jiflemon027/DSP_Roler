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
        "alice@example.com,Alice,Smith,Engineer,IT,\"GroupA;GroupB\",u001,e001\n",
        encoding="utf-8",
    )
    return csv_path
