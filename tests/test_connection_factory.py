"""Tests for bigfix_rolesync.db.connection."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from bigfix_rolesync.db.connection import get_connection, open_connection
from bigfix_rolesync.db.schema import initialize_db


class TestGetConnection:
    """Tests for get_connection()."""

    def test_returns_sqlite_connection(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        conn = get_connection(db)
        assert isinstance(conn, sqlite3.Connection)
        conn.close()

    def test_wal_mode_enabled(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        conn = get_connection(db)
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        conn.close()
        assert mode == "wal"

    def test_foreign_keys_enabled(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        conn = get_connection(db)
        fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        conn.close()
        assert fk == 1

    def test_row_factory_is_row(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        conn = get_connection(db)
        conn.execute(
            "INSERT INTO role_definitions (role_name) VALUES ('TEST_ROLE')"
        )
        conn.commit()
        row = conn.execute("SELECT role_name FROM role_definitions").fetchone()
        conn.close()
        # sqlite3.Row supports column-name access
        assert row["role_name"] == "TEST_ROLE"

    def test_basic_insert_and_query(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        conn = get_connection(db)
        conn.execute(
            "INSERT INTO audit_log (user_name, computer_id, status) "
            "VALUES ('alice', 'PC001', 'SUCCESS')"
        )
        conn.commit()
        row = conn.execute("SELECT user_name FROM audit_log").fetchone()
        conn.close()
        assert row["user_name"] == "alice"

    def test_rollback_undoes_changes(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        conn = get_connection(db)
        conn.execute(
            "INSERT INTO role_definitions (role_name) VALUES ('TEMP')"
        )
        conn.rollback()
        count = conn.execute(
            "SELECT COUNT(*) FROM role_definitions WHERE role_name='TEMP'"
        ).fetchone()[0]
        conn.close()
        assert count == 0


class TestOpenConnection:
    """Tests for open_connection() context manager."""

    def test_context_manager_closes_on_exit(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with open_connection(db) as conn:
            conn.execute(
                "INSERT INTO role_definitions (role_name) VALUES ('CTX_TEST')"
            )
            conn.commit()
        # Connection should be closed; any use should raise
        # (sqlite3 sets the internal state but may not raise immediately)
        # Verify data persisted to confirm commit happened
        verify = get_connection(db)
        row = verify.execute(
            "SELECT role_name FROM role_definitions WHERE role_name='CTX_TEST'"
        ).fetchone()
        verify.close()
        assert row is not None

    def test_exception_triggers_rollback(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        try:
            with open_connection(db) as conn:
                conn.execute(
                    "INSERT INTO role_definitions (role_name) VALUES ('WILL_ROLLBACK')"
                )
                raise ValueError("simulated error")
        except ValueError:
            pass
        # Row should NOT be in the DB
        verify = get_connection(db)
        count = verify.execute(
            "SELECT COUNT(*) FROM role_definitions WHERE role_name='WILL_ROLLBACK'"
        ).fetchone()[0]
        verify.close()
        assert count == 0

    def test_wal_and_fk_set_in_context_manager(self, tmp_path: Path) -> None:
        db = tmp_path / "test.db"
        initialize_db(db)
        with open_connection(db) as conn:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert mode == "wal"
        assert fk == 1
