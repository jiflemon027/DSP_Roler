"""Tests for bigfix_rolesync.audit.audit_logger."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from bigfix_rolesync.audit.audit_logger import AuditLogger
from bigfix_rolesync.db.connection import open_connection


class TestAuditLoggerFileWrite:
    """Tests for file write behaviour."""

    def test_writes_to_audit_log_file(self, temp_db_path: Path, temp_log_dir: Path) -> None:
        logger = AuditLogger(db_path=temp_db_path, log_dir=temp_log_dir)
        logger.log_role_change("alice", "PC001", None, "ADMIN")
        log_file = temp_log_dir / "audit.log"
        assert log_file.exists()
        lines = [l for l in log_file.read_text(encoding="utf-8").splitlines() if l.strip()]
        assert len(lines) == 1

    def test_file_entry_is_valid_json(self, temp_db_path: Path, temp_log_dir: Path) -> None:
        logger = AuditLogger(db_path=temp_db_path, log_dir=temp_log_dir)
        logger.log_role_change("bob", "PC002", "USER", "ADMIN")
        log_file = temp_log_dir / "audit.log"
        line = log_file.read_text(encoding="utf-8").strip()
        parsed = json.loads(line)
        assert isinstance(parsed, dict)

    def test_file_entry_required_fields(self, temp_db_path: Path, temp_log_dir: Path) -> None:
        logger = AuditLogger(db_path=temp_db_path, log_dir=temp_log_dir)
        logger.log_role_change("carol", "PC003", "USER", "ADMIN",
                               task_id="T001", status="SUCCESS")
        log_file = temp_log_dir / "audit.log"
        parsed = json.loads(log_file.read_text(encoding="utf-8").strip())
        assert "ts" in parsed
        assert parsed["user_name"] == "carol"
        assert parsed["computer_id"] == "PC003"
        assert parsed["old_role"] == "USER"
        assert parsed["new_role"] == "ADMIN"
        assert parsed["task_id"] == "T001"
        assert parsed["status"] == "SUCCESS"

    def test_writes_multiple_entries(self, temp_db_path: Path, temp_log_dir: Path) -> None:
        logger = AuditLogger(db_path=temp_db_path, log_dir=temp_log_dir)
        for i in range(10):
            logger.log_role_change(f"user{i}", f"PC{i:03d}", None, "ADMIN")
        log_file = temp_log_dir / "audit.log"
        lines = [l for l in log_file.read_text(encoding="utf-8").splitlines() if l.strip()]
        assert len(lines) == 10

    def test_no_log_dir_skips_file_write(self, temp_db_path: Path) -> None:
        """When log_dir is None, file write is skipped (DB still written)."""
        logger = AuditLogger(db_path=temp_db_path, log_dir=None)
        logger.log_role_change("dave", "PC004", None, "USER")
        # Verify DB was written
        with open_connection(temp_db_path) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE user_name='dave'"
            ).fetchone()[0]
        assert count == 1


class TestAuditLoggerDbWrite:
    """Tests for SQLite write behaviour."""

    def test_writes_to_audit_log_table(self, temp_db_path: Path) -> None:
        logger = AuditLogger(db_path=temp_db_path)
        logger.log_role_change("eve", "PC005", "NONE", "ADMIN")
        with open_connection(temp_db_path) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE user_name='eve'"
            ).fetchone()[0]
        assert count == 1

    def test_db_row_fields_correct(self, temp_db_path: Path) -> None:
        logger = AuditLogger(db_path=temp_db_path)
        logger.log_role_change(
            "frank", "PC006", "USER", "ADMIN",
            task_id="T-42", status="DRY_RUN",
            source_attrs={"dept": "IT"},
        )
        with open_connection(temp_db_path) as conn:
            row = conn.execute(
                "SELECT * FROM audit_log WHERE user_name='frank'"
            ).fetchone()
        assert row["user_name"] == "frank"
        assert row["old_role"] == "USER"
        assert row["new_role"] == "ADMIN"
        assert row["task_id"] == "T-42"
        assert row["status"] == "DRY_RUN"
        # source_attrs should be JSON string
        assert '"dept"' in row["source_attrs"]

    def test_writes_ten_events(self, temp_db_path: Path) -> None:
        logger = AuditLogger(db_path=temp_db_path)
        for i in range(10):
            logger.log_role_change(f"user{i}", f"PC{i:03d}", None, "ADMIN")
        with open_connection(temp_db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
        assert count == 10

    def test_db_failure_does_not_raise(
        self, temp_db_path: Path, temp_log_dir: Path
    ) -> None:
        """Graceful degradation: DB failure logs error but file write succeeds."""
        logger = AuditLogger(db_path=temp_db_path, log_dir=temp_log_dir)
        # Patch open_connection to raise an error so the DB write fails
        with patch("bigfix_rolesync.audit.audit_logger.open_connection",
                   side_effect=Exception("DB down")):
            # Should not raise — graceful degradation
            logger.log_role_change("grace", "PC007", None, "ADMIN")
        # File should still have the entry (file write happens before DB write)
        log_file = temp_log_dir / "audit.log"
        assert log_file.exists()
        lines = [l for l in log_file.read_text(encoding="utf-8").splitlines() if l.strip()]
        assert len(lines) == 1

    def test_timestamp_is_consistent_file_and_db(
        self, temp_db_path: Path, temp_log_dir: Path
    ) -> None:
        """Both file and DB entries share the same timestamp."""
        logger = AuditLogger(db_path=temp_db_path, log_dir=temp_log_dir)
        logger.log_role_change("hal", "PC008", None, "ADMIN")
        log_file = temp_log_dir / "audit.log"
        file_ts = json.loads(log_file.read_text(encoding="utf-8").strip())["ts"]
        with open_connection(temp_db_path) as conn:
            db_ts = conn.execute(
                "SELECT timestamp FROM audit_log WHERE user_name='hal'"
            ).fetchone()[0]
        assert file_ts == db_ts
