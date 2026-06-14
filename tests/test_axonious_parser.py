"""Tests for AxoniousParser — FUN-01.3 (CSV parsing) and FUN-01.4 (required-field validation)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

# Skip entire module if the production module does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest.axonious_parser")

from bigfix_rolesync.ingest.axonious_parser import AxoniousParser  # noqa: E402


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

_HEADER = "email,firstName,lastName,title,department,adGroups,userId,entraid\n"


def _make_csv(tmp_path: Path, rows: list[str]) -> Path:
    """Write a CSV file with the standard Axonious header and given data rows."""
    p = tmp_path / "axonious.csv"
    p.write_text(_HEADER + "\n".join(rows), encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Parse happy-path tests
# ---------------------------------------------------------------------------


class TestAxoniousParserParse:
    """Tests for CSV parsing and adGroups splitting (FUN-01.3)."""

    def test_parse_valid_csv(self, temp_csv_file: Path) -> None:
        """parse() reads a valid Axonious CSV and returns a list of dicts with
        email preserved exactly as 'alice@example.com' (case-preserved, D-19)."""
        parser = AxoniousParser()
        rows = parser.parse(temp_csv_file)
        assert len(rows) == 1
        assert rows[0]["email"] == "alice@example.com"

    def test_adgroups_split(self, temp_csv_file: Path) -> None:
        """parse() stores adGroups as the raw pipe-delimited string in the
        returned dict (D-17); adGroups_list is the split list."""
        parser = AxoniousParser()
        rows = parser.parse(temp_csv_file)
        assert len(rows) == 1
        assert rows[0]["adGroups"] == "GroupA|GroupB"
        assert rows[0]["adGroups_list"] == ["GroupA", "GroupB"]


# ---------------------------------------------------------------------------
# Validation / skip tests
# ---------------------------------------------------------------------------


class TestAxoniousParserValidation:
    """Tests for required-field validation and row skipping (FUN-01.4)."""

    def test_skip_missing_email(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        """parse() skips rows where the email field is empty and logs a WARNING
        that includes the row number and the missing field name 'email'."""
        csv_file = _make_csv(tmp_path, [",,Smith,Engineer,IT,GroupA|GroupB,u001,e001"])
        with caplog.at_level(logging.WARNING, logger="bigfix_rolesync"):
            parser = AxoniousParser()
            rows = parser.parse(csv_file)
        assert len(rows) == 0
        warning_records = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_records) >= 1
        # Must mention "email" and the row number (2 — header is row 1)
        assert any("email" in r.message for r in warning_records)
        assert any("2" in str(r.__dict__.get("ctx", r.message)) for r in warning_records)

    def test_skip_missing_title(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        """parse() skips rows where the title field is empty and logs a WARNING
        that includes the row number and the missing field name 'title'."""
        csv_file = _make_csv(tmp_path, ["alice@example.com,Alice,Smith,,IT,GroupA|GroupB,u001,e001"])
        with caplog.at_level(logging.WARNING, logger="bigfix_rolesync"):
            parser = AxoniousParser()
            rows = parser.parse(csv_file)
        assert len(rows) == 0
        warning_records = [r for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_records) >= 1
        assert any("title" in r.message for r in warning_records)
