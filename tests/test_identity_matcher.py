"""Tests for identity_matcher.py — three-strategy cascade, case-sensitivity, stg_unmatched."""

from __future__ import annotations

import datetime

import pytest

# Skip entire module if the production module does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest.identity_matcher")

from bigfix_rolesync.ingest import IdentityMatcher  # noqa: E402
from bigfix_rolesync.ingest import StagingManager  # noqa: E402


# ---------------------------------------------------------------------------
# Fixture: staging tables + one pre-loaded Axonious user (jsmith)
# ---------------------------------------------------------------------------

@pytest.fixture
def populated_staging(staging_conn):
    """Yield a staging_conn with tables created and one jsmith Axonious row loaded.

    jsmith has:
      userId    = "jsmith"       (strategy 1 match)
      email     = "jsmith@example.com"  (prefix "jsmith" for strategy 2)
      entraid   = "jsmith@corp.onmicrosoft.com"  (prefix "jsmith" for strategy 3)
    """
    sm = StagingManager(staging_conn)
    sm.create_tables()

    axonious_row = {
        "email": "jsmith@example.com",
        "firstName": "John",
        "lastName": "Smith",
        "title": "Engineer",
        "department": "IT",
        "adGroups": "GroupA|GroupB",
        "userId": "jsmith",
        "entraid": "jsmith@corp.onmicrosoft.com",
    }
    sm.load_axonious_users([axonious_row])
    return staging_conn


class TestIdentityMatcherStrategies:
    """Tests for the three-strategy identity matching cascade (D-10)."""

    def test_three_strategies(self, populated_staging) -> None:
        """match() resolves BigFix username 'jsmith' via userId (strategy 1, D-10);
        matched users produce no row in stg_unmatched."""
        conn = populated_staging

        bigfix_rows = [
            {
                "computer_id": "11111",
                "user_name": "jsmith",
                "snapshot_date": datetime.date.today(),
            }
        ]
        axonious_rows = [
            {
                "email": "jsmith@example.com",
                "userId": "jsmith",
                "entraid": "jsmith@corp.onmicrosoft.com",
            }
        ]

        matcher = IdentityMatcher()
        matcher.match(conn, bigfix_rows, axonious_rows)

        # jsmith matched — stg_unmatched must be empty
        unmatched_count = conn.execute(
            "SELECT COUNT(*) FROM stg_unmatched"
        ).fetchone()[0]
        assert unmatched_count == 0

    def test_email_prefix_strategy(self, populated_staging) -> None:
        """match() resolves via email prefix (strategy 2, D-10) when userId doesn't match."""
        conn = populated_staging

        bigfix_rows = [
            {
                "computer_id": "11111",
                "user_name": "jsmith",
                "snapshot_date": datetime.date.today(),
            }
        ]
        # Axonious row has no userId, but email prefix matches
        axonious_rows = [
            {
                "email": "jsmith@example.com",
                "userId": "",          # blank — forces strategy 2
                "entraid": "jsmith@corp.onmicrosoft.com",
            }
        ]

        matcher = IdentityMatcher()
        matcher.match(conn, bigfix_rows, axonious_rows)

        unmatched_count = conn.execute(
            "SELECT COUNT(*) FROM stg_unmatched"
        ).fetchone()[0]
        assert unmatched_count == 0

    def test_case_sensitive_no_match(self, populated_staging) -> None:
        """match() does NOT match when casing differs (D-11 — case-sensitive matching).
        BigFix username 'JSmith' must NOT match Axonious userId 'jsmith'."""
        conn = populated_staging

        bigfix_rows = [
            {
                "computer_id": "11111",
                "user_name": "JSmith",   # capital J — should NOT match 'jsmith'
                "snapshot_date": datetime.date.today(),
            }
        ]
        axonious_rows = [
            {
                "email": "jsmith@example.com",
                "userId": "jsmith",
                "entraid": "jsmith@corp.onmicrosoft.com",
            }
        ]

        matcher = IdentityMatcher()
        matcher.match(conn, bigfix_rows, axonious_rows)

        # Case mismatch → unmatched
        unmatched_count = conn.execute(
            "SELECT COUNT(*) FROM stg_unmatched"
        ).fetchone()[0]
        assert unmatched_count == 1

        row = conn.execute(
            "SELECT bigfix_username FROM stg_unmatched"
        ).fetchone()
        assert row[0] == "JSmith"

    def test_wagga_never_matched(self, populated_staging) -> None:
        """'Wagga' placeholder is guarded defensively: even if somehow passed to
        IdentityMatcher, it must not appear in stg_unmatched (D-12)."""
        conn = populated_staging

        # D-12: Wagga should be filtered upstream, but IdentityMatcher has a defensive guard
        bigfix_rows = [
            {
                "computer_id": "22222",
                "user_name": "Wagga",
                "snapshot_date": datetime.date.today(),
            }
        ]
        axonious_rows = []

        matcher = IdentityMatcher()
        matcher.match(conn, bigfix_rows, axonious_rows)

        # Wagga must not appear in stg_unmatched
        unmatched_count = conn.execute(
            "SELECT COUNT(*) FROM stg_unmatched"
        ).fetchone()[0]
        assert unmatched_count == 0

    def test_unmatched_persisted(self, populated_staging) -> None:
        """When no strategy matches a BigFix username, the unmatched pair is inserted
        into stg_unmatched with computer_id, bigfix_username, and reason (D-13);
        no WARNING is logged per miss."""
        conn = populated_staging

        bigfix_rows = [
            {
                "computer_id": "33333",
                "user_name": "svc_backup",   # service account — not in Axonious
                "snapshot_date": datetime.date.today(),
            }
        ]
        axonious_rows = []  # empty — no match possible

        matcher = IdentityMatcher()
        matcher.match(conn, bigfix_rows, axonious_rows)

        unmatched_count = conn.execute(
            "SELECT COUNT(*) FROM stg_unmatched"
        ).fetchone()[0]
        assert unmatched_count == 1

        row = conn.execute(
            "SELECT computer_id, bigfix_username, reason FROM stg_unmatched"
        ).fetchone()
        assert row[0] == "33333"
        assert row[1] == "svc_backup"
        assert row[2] == "no_match"

    def test_duplicate_unmatched_deduped(self, populated_staging) -> None:
        """When the same unmatched username appears on multiple BigFix computers,
        stg_unmatched has only ONE row for that username (seen-set deduplication)."""
        conn = populated_staging

        bigfix_rows = [
            {
                "computer_id": "11111",
                "user_name": "svc_deploy",
                "snapshot_date": datetime.date.today(),
            },
            {
                "computer_id": "22222",
                "user_name": "svc_deploy",  # same username, different computer
                "snapshot_date": datetime.date.today(),
            },
        ]
        axonious_rows = []

        matcher = IdentityMatcher()
        matcher.match(conn, bigfix_rows, axonious_rows)

        unmatched_count = conn.execute(
            "SELECT COUNT(*) FROM stg_unmatched"
        ).fetchone()[0]
        # Only one row despite two bigfix rows with the same username
        assert unmatched_count == 1
