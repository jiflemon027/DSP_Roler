"""Tests for bigfix_rolesync.db.schema."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from bigfix_rolesync.db.schema import initialize_db


class TestInitializeDb:
    """Tests for initialize_db()."""

    def test_creates_db_file(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        assert not db.exists()
        initialize_db(db)
        assert db.exists()

    def test_creates_parent_directory(self, tmp_path: Path) -> None:
        db = tmp_path / "nested" / "deep" / "test.db"
        initialize_db(db)
        assert db.exists()

    def test_idempotent_called_twice(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        initialize_db(db)  # must not raise

    def test_all_four_tables_created(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with sqlite3.connect(str(db)) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        assert "role_definitions" in tables
        assert "role_rules" in tables
        assert "results" in tables
        assert "audit_log" in tables

    def test_six_indexes_created(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with sqlite3.connect(str(db)) as conn:
            indexes = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='index'"
                ).fetchall()
                if not row[0].startswith("sqlite_autoindex")
            }
        assert len(indexes) >= 6

    def test_wal_mode_enabled(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with sqlite3.connect(str(db)) as conn:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode == "wal"

    def test_foreign_key_constraint_enforced(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with sqlite3.connect(str(db)) as conn:
            conn.execute("PRAGMA foreign_keys=ON")
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO role_rules "
                    "(role_id, condition_type, condition_value) "
                    "VALUES (9999, 'ad_group', 'GroupA')"
                )

    def test_role_definitions_columns(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with sqlite3.connect(str(db)) as conn:
            cols = {
                row[1]
                for row in conn.execute("PRAGMA table_info(role_definitions)").fetchall()
            }
        expected = {"role_id", "role_name", "description", "priority",
                    "active_flag", "created_at", "updated_by"}
        assert expected <= cols

    def test_results_composite_primary_key(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with sqlite3.connect(str(db)) as conn:
            # Insert one row
            conn.execute(
                "INSERT INTO results (user_name, computer_id, assigned_role) "
                "VALUES ('alice', 'PC001', 'ADMIN')"
            )
            conn.commit()
            # Inserting duplicate composite key should fail
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO results (user_name, computer_id, assigned_role) "
                    "VALUES ('alice', 'PC001', 'USER')"
                )

    def test_audit_log_columns(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with sqlite3.connect(str(db)) as conn:
            cols = {
                row[1]
                for row in conn.execute("PRAGMA table_info(audit_log)").fetchall()
            }
        expected = {"id", "timestamp", "user_name", "computer_id",
                    "old_role", "new_role", "source_attrs", "task_id",
                    "status", "details"}
        assert expected <= cols
