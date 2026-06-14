"""Wave 0 stubs for staging.py — all tests skipped until Wave 3 implements."""

from __future__ import annotations

import pytest

# Skip entire module if the production module does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest.staging")

from bigfix_rolesync.ingest import StagingManager  # noqa: E402


class TestStagingManagerCreateTables:
    """Tests for DDL: table and index creation (FUN-01.5)."""

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_create_tables(self, staging_conn) -> None:
        """create_tables() creates all three staging tables (stg_bigfix_computers,
        stg_axonious_users, stg_unmatched) and at least three indexes to support
        Phase 3 identity joins (FUN-01.5 DDL requirement)."""
        pass


class TestStagingManagerLoad:
    """Tests for bulk data loading into staging tables (FUN-01.5)."""

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_load_bigfix(self, staging_conn) -> None:
        """load_bigfix_computers() inserts a list of BigFix records into
        stg_bigfix_computers; each record has computer_id, user_name, and
        snapshot_date."""
        pass

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_load_axonious(self, staging_conn) -> None:
        """load_axonious_users() inserts a list of Axonious rows into
        stg_axonious_users; all CSV columns are preserved (FUN-01.5)."""
        pass
