"""Dual-write audit logger for BigFix-RoleSync.

Every role-change event is persisted to two destinations simultaneously:
  1. audit.log (file) — immutable, append-only, JSON-per-line (D-02)
  2. audit_log (SQLite table) — queryable, exportable

Both writes share the same timestamp to ensure consistency.
If the DB write fails the file write still succeeds (graceful degradation).

Design decisions (CONTEXT.md):
  D-02  JSON format in both file and DB timestamp field
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bigfix_rolesync.db.connection import open_connection


class AuditLogger:
    """Writes role-change events to both the audit file and the SQLite table.

    Args:
        db_path: Path to the SQLite database file.
        log_dir: Directory where audit.log lives.  If None the file-write is
                 skipped (useful in tests that only test DB writes).
    """

    def __init__(
        self,
        db_path: str | Path,
        log_dir: str | Path | None = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._log_dir = Path(log_dir) if log_dir else None
        self._logger = logging.getLogger("bigfix_rolesync.audit")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def log_role_change(
        self,
        user_name: str,
        computer_id: str,
        old_role: str | None,
        new_role: str | None,
        task_id: str | None = None,
        status: str = "SUCCESS",
        source_attrs: dict[str, Any] | None = None,
        details: str | None = None,
    ) -> None:
        """Record a role-change event.

        The timestamp is generated once and used for both the file write and
        the DB write to ensure they match exactly.

        Args:
            user_name:    Identity of the affected user.
            computer_id:  BigFix computer identifier.
            old_role:     Role before the change (None for new assignments).
            new_role:     Role after the change (None for role removals).
            task_id:      BigFix task ID dispatched for this change (if any).
            status:       Outcome string, e.g. 'SUCCESS', 'FAILED', 'DRY_RUN'.
            source_attrs: Optional dict of source attributes (serialised to JSON).
            details:      Free-text details or error description.
        """
        ts = datetime.now(tz=timezone.utc).isoformat()

        event: dict[str, Any] = {
            "ts": ts,
            "user_name": user_name,
            "computer_id": computer_id,
            "old_role": old_role,
            "new_role": new_role,
            "task_id": task_id,
            "status": status,
        }
        if source_attrs is not None:
            event["source_attrs"] = source_attrs
        if details is not None:
            event["details"] = details

        # 1. Write to audit.log (file)
        self._write_to_file(event)

        # 2. Write to audit_log table (DB) — graceful degradation on failure
        self._write_to_db(ts, user_name, computer_id, old_role, new_role,
                          task_id, status, source_attrs, details)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _write_to_file(self, event: dict[str, Any]) -> None:
        """Append a JSON line to audit.log."""
        if self._log_dir is None:
            return
        log_path = self._log_dir / "audit.log"
        try:
            self._log_dir.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event, default=str, ensure_ascii=False) + "\n")
        except OSError as exc:
            # Log the failure to the Python logger but continue
            self._logger.error(
                "Failed to write to audit.log",
                extra={"ctx": {"error": str(exc), "path": str(log_path)}},
            )

    def _write_to_db(
        self,
        ts: str,
        user_name: str,
        computer_id: str,
        old_role: str | None,
        new_role: str | None,
        task_id: str | None,
        status: str,
        source_attrs: dict[str, Any] | None,
        details: str | None,
    ) -> None:
        """Insert a row into audit_log.  Logs error and continues on failure."""
        source_json = json.dumps(source_attrs, default=str) if source_attrs else None
        try:
            with open_connection(self._db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO audit_log
                        (timestamp, user_name, computer_id, old_role, new_role,
                         source_attrs, task_id, status, details)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (ts, user_name, computer_id, old_role, new_role,
                     source_json, task_id, status, details),
                )
                conn.commit()
        except Exception as exc:  # noqa: BLE001
            self._logger.error(
                "Failed to write audit_log to DB",
                extra={"ctx": {"error": str(exc), "user_name": user_name}},
            )
