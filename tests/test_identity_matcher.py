"""Wave 0 stubs for identity_matcher.py — all tests skipped until Wave 3 implements."""

from __future__ import annotations

import pytest

# Skip entire module if the production module does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest.identity_matcher")

from bigfix_rolesync.ingest import IdentityMatcher  # noqa: E402


class TestIdentityMatcherStrategies:
    """Tests for the three-strategy identity matching cascade (D-10)."""

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_three_strategies(self, staging_conn) -> None:
        """match() tries userId direct match, then email prefix, then entraid prefix
        in priority order (D-10 cascade); the first positive match wins and no
        unmatched row is written for a successfully matched user."""
        pass

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_case_sensitive_no_match(self, staging_conn) -> None:
        """match() does not match when casing differs between BigFix username and
        Axonious userId/email-prefix/entraid-prefix (D-11: matching is case-sensitive)."""
        pass

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_wagga_never_matched(self, staging_conn) -> None:
        """'Wagga' is never passed to IdentityMatcher (D-12); if it somehow arrives,
        it must not produce a match row in stg_bigfix_computers or any other table."""
        pass

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_unmatched_persisted(self, staging_conn) -> None:
        """When no strategy matches a BigFix username, the unmatched pair is inserted
        into stg_unmatched with computer_id, bigfix_username, and reason (D-13);
        no WARNING is logged per miss."""
        pass
