"""Tests for staging.py — StagingManager DDL, bulk load, open_staging_db."""

from __future__ import annotations

import datetime

import pytest

# Skip entire module if the production module does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest.staging")

from bigfix_rolesync.ingest import StagingManager  # noqa: E402
from bigfix_rolesync.ingest.staging import open_staging_db  # noqa: E402


class TestStagingManagerCreateTables:
    """Tests for DDL: table and index creation (FUN-01.5)."""

    def test_create_tables(self, staging_conn) -> None:
        """create_tables() creates all three staging tables (stg_bigfix_computers,
        stg_axonious_users, stg_unmatched) and three indexes to support
        Phase 3 identity joins (FUN-01.5 DDL requirement)."""
        sm = StagingManager(staging_conn)
        sm.create_tables()

        # Verify all three tables exist via information_schema
        table_names = {
            row[0]
            for row in staging_conn.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'main'"
            ).fetchall()
        }
        assert "stg_bigfix_computers" in table_names
        assert "stg_axonious_users" in table_names
        assert "stg_unmatched" in table_names

        # Verify at least three indexes exist via duckdb_indexes()
        index_names = {
            row[0]
            for row in staging_conn.execute(
                "SELECT index_name FROM duckdb_indexes()"
            ).fetchall()
        }
        assert "idx_bf_username" in index_names
        assert "idx_ax_userId" in index_names
        assert "idx_ax_email" in index_names


class TestStagingManagerLoad:
    """Tests for bulk data loading into staging tables (FUN-01.5)."""

    def test_load_bigfix(self, staging_conn) -> None:
        """load_bigfix_computers() inserts a list of BigFix records into
        stg_bigfix_computers; count should match inserted records; computer_name
        may be None (Pitfall 4: D-04 relevance does not return computer names)."""
        sm = StagingManager(staging_conn)
        sm.create_tables()

        today = datetime.date.today()
        records = [
            {
                "computer_id": "11111",
                "computer_name": None,  # NULL: D-04 relevance returns no computer name
                "user_name": "jsmith",
                "snapshot_date": today,
            },
            {
                "computer_id": "11111",
                "computer_name": None,
                "user_name": "bjones",
                "snapshot_date": today,
            },
        ]
        sm.load_bigfix_computers(records)

        count = staging_conn.execute(
            "SELECT COUNT(*) FROM stg_bigfix_computers"
        ).fetchone()[0]
        assert count == 2

    def test_load_axonious(self, staging_conn) -> None:
        """load_axonious_users() inserts rows into stg_axonious_users; extra CSV
        columns beyond the 8 D-15 columns are silently dropped; only 8 columns stored."""
        sm = StagingManager(staging_conn)
        sm.create_tables()

        # Row with extra columns beyond the 8 defined in D-15
        rows = [
            {
                "email": "jsmith@example.com",
                "firstName": "John",
                "lastName": "Smith",
                "title": "Engineer",
                "department": "IT",
                "adGroups": "GroupA|GroupB",
                "userId": "jsmith",
                "entraid": "jsmith@corp.onmicrosoft.com",
                "adGroups_list": ["GroupA", "GroupB"],  # extra — must be dropped
                "extra_col": "ignored",  # extra — must be dropped
            }
        ]
        sm.load_axonious_users(rows)

        count = staging_conn.execute(
            "SELECT COUNT(*) FROM stg_axonious_users"
        ).fetchone()[0]
        assert count == 1

        # Verify only the 8 D-15 columns are queryable (not extras)
        row = staging_conn.execute(
            "SELECT email, firstName, userId, entraid FROM stg_axonious_users"
        ).fetchone()
        assert row[0] == "jsmith@example.com"
        assert row[1] == "John"
        assert row[2] == "jsmith"
        assert row[3] == "jsmith@corp.onmicrosoft.com"


class TestOpenStagingDb:
    """Tests for open_staging_db() context manager."""

    def test_open_staging_db_yields_connection(self) -> None:
        """open_staging_db() yields a working DuckDB connection."""
        with open_staging_db() as conn:
            result = conn.execute("SELECT 42").fetchone()[0]
        assert result == 42
