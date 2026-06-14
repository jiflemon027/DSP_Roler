"""Axonious CSV parser for BigFix-RoleSync.

Reads the daily Axonious directory export CSV and returns a list of plain
dicts, one per valid data row.

Design decisions (CONTEXT.md):
  D-17  adGroups is pipe-delimited; raw string stored in dict under "adGroups";
        a split list is exposed as "adGroups_list" for downstream convenience.
        StagingManager stores the raw pipe string in DuckDB — never the list.
  D-18  Required fields: email AND title.  Rows missing either are skipped
        with a WARNING log that names the row number and the missing fields.
  D-19  Whitespace is trimmed from all string values; case is preserved.
        Matching downstream is case-sensitive (D-11).

Encoding fallback (RESEARCH.md Pitfall 3):
  utf-8-sig is attempted first (handles UTF-8 with or without BOM, common from
  Excel/Windows exports).  If a UnicodeDecodeError is raised, cp1252 is tried
  as a fallback to handle Windows-1252 encoded files.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from bigfix_rolesync.logging.setup import LoggerFactory

# Fields that must be present and non-empty for a row to be accepted (D-18).
_REQUIRED_FIELDS: frozenset[str] = frozenset({"email", "title"})

# Encoding order to try when opening the CSV (RESEARCH.md Pitfall 3).
_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "cp1252")


class AxoniousParser:
    """Parses the daily Axonious CSV export into a list of plain dicts.

    The parser is stateless; all parameters are passed to :meth:`parse`.

    Each returned dict preserves all columns from the CSV header, with:
    - All string values whitespace-trimmed; case preserved (D-19).
    - ``adGroups``: raw pipe-delimited string as exported (D-17).
    - ``adGroups_list``: convenience split of ``adGroups`` on ``"|"``.
    """

    def __init__(self) -> None:
        self._logger: logging.Logger = LoggerFactory.get_logger("ingest.axonious")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def parse(self, csv_path: str | Path) -> list[dict]:
        """Read *csv_path* and return valid Axonious rows as a list of dicts.

        Args:
            csv_path: Path to the Axonious CSV file.

        Returns:
            List of dicts, one per accepted data row.  Every dict contains all
            CSV columns with string values whitespace-trimmed, plus the extra
            ``adGroups_list`` key.

        Raises:
            FileNotFoundError: If *csv_path* does not exist.
            UnicodeDecodeError: If the file cannot be decoded with either
                ``utf-8-sig`` or ``cp1252``.
        """
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"Axonious CSV not found: {path}")

        rows: list[dict] = []
        used_encoding: str | None = None

        for encoding in _ENCODINGS:
            try:
                with path.open("r", encoding=encoding, newline="") as fh:
                    reader = csv.DictReader(fh)
                    for lineno, row in enumerate(reader, start=2):
                        accepted = self._process_row(row, lineno)
                        if accepted is not None:
                            rows.append(accepted)
                used_encoding = encoding
                break  # success — no need to try the next encoding
            except UnicodeDecodeError:
                if encoding == _ENCODINGS[-1]:
                    raise  # exhausted all fallbacks; propagate

        if used_encoding is not None:
            self._logger.info(
                "Axonious CSV parsed",
                extra={"ctx": {"encoding": used_encoding, "rows_accepted": len(rows)}},
            )

        return rows

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _process_row(self, row: dict, lineno: int) -> dict | None:
        """Validate and normalise a single CSV row.

        Trims whitespace from all string values (D-19), checks required fields
        (D-18), and enriches ``adGroups`` with a split list (D-17).

        Args:
            row: Raw dict from ``csv.DictReader`` (values may have extra whitespace).
            lineno: 1-based line number in the file (header is line 1, first
                    data row is line 2).

        Returns:
            Normalised row dict, or ``None`` if the row should be skipped.
        """
        # D-19: trim whitespace from all string values; preserve case.
        normalised: dict = {
            k: (v.strip() if isinstance(v, str) else v)
            for k, v in row.items()
        }

        # D-18: check required fields are non-empty after trimming.
        missing = sorted(f for f in _REQUIRED_FIELDS if not normalised.get(f))
        if missing:
            self._logger.warning(
                f"Skipping CSV row {lineno}: missing required fields {missing}",
                extra={"ctx": {"row": lineno, "missing": missing}},
            )
            return None

        # D-17: expose adGroups as both the raw pipe string and a split list.
        raw_groups: str = normalised.get("adGroups", "")
        normalised["adGroups"] = raw_groups  # raw string — stored in DuckDB as-is
        normalised["adGroups_list"] = raw_groups.split("|") if raw_groups else []

        return normalised
