"""Wave 0 stubs for axonious_parser.py — all tests skipped until Wave 3 implements."""

from __future__ import annotations

import pytest

# Skip entire module if the production module does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest.axonious_parser")

from bigfix_rolesync.ingest import AxoniousParser  # noqa: E402


class TestAxoniousParserParse:
    """Tests for CSV parsing and adGroups splitting (FUN-01.3)."""

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_parse_valid_csv(self) -> None:
        """parse() reads a valid Axonious CSV and returns a list of dicts with all
        expected columns (email, firstName, lastName, title, department, adGroups,
        userId, entraid)."""
        pass

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_adgroups_split(self) -> None:
        """parse() stores adGroups as the raw pipe-delimited string in the returned
        dict (D-17); the raw string is preserved for downstream use."""
        pass


class TestAxoniousParserValidation:
    """Tests for required-field validation and row skipping (FUN-01.4)."""

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_skip_missing_email(self) -> None:
        """parse() skips rows where the email field is missing or empty, and logs a
        WARNING with the row number and the missing field name."""
        pass

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_skip_missing_title(self) -> None:
        """parse() skips rows where the title field is missing or empty, and logs a
        WARNING with the row number and the missing field name."""
        pass
