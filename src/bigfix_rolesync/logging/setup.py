"""Logging infrastructure for BigFix-RoleSync.

Implements a JSON-per-line log format with three separate log files:
  execution.log  — general application flow (all levels)
  audit.log      — role-change audit trail (INFO+)
  error.log      — warnings and errors only

Each file uses TimedRotatingFileHandler with daily midnight rotation and
30-day retention (D-01, D-02, D-03).

JSON format (D-02):
  {
    "ts": "2026-06-10T14:30:45.123456+00:00",   # ISO 8601 UTC
    "level": "INFO",
    "module": "config.loader",
    "msg": "Config loaded",
    "ctx": {"key": "value"}                       # optional structured data
  }
"""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# JSON Formatter
# ---------------------------------------------------------------------------

class JSONFormatter(logging.Formatter):
    """Formats log records as a single JSON object per line.

    Structured context can be passed via the ``ctx`` keyword argument in
    ``extra``::

        logger.info("Config loaded", extra={"ctx": {"path": "/etc/config.json"}})
    """

    def format(self, record: logging.LogRecord) -> str:
        # Ensure record.message is populated (needed by formatMessage)
        record.message = record.getMessage()

        # UTC ISO 8601 timestamp with microseconds
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat()

        entry: dict[str, Any] = {
            "ts": ts,
            "level": record.levelname,
            "module": record.name,
            "msg": record.message,
        }

        # Include ctx if provided
        ctx = getattr(record, "ctx", None)
        if ctx is not None:
            entry["ctx"] = ctx

        # Attach exception info if present
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)

        return json.dumps(entry, default=str, ensure_ascii=False)


# ---------------------------------------------------------------------------
# LoggerFactory
# ---------------------------------------------------------------------------

class LoggerFactory:
    """Configures and provides loggers backed by three rotating file handlers.

    Usage::

        factory = LoggerFactory(log_dir="/var/log/rolesync", level="INFO")
        factory.configure()                     # call once at startup
        logger = LoggerFactory.get_logger("config.loader")

    All loggers are children of the ``bigfix_rolesync`` namespace.  The
    factory attaches three file handlers to the root namespace logger:
      - execution.log   (all levels)
      - audit.log       (INFO and above)
      - error.log       (WARNING and above)
    """

    _configured: bool = False
    _root_logger_name: str = "bigfix_rolesync"

    def __init__(
        self,
        log_dir: str | Path,
        level: str = "INFO",
        backup_count: int = 30,
    ) -> None:
        """
        Args:
            log_dir: Directory where log files will be created.
            level: Root log level string (DEBUG/INFO/WARNING/ERROR/CRITICAL).
            backup_count: Number of rotated files to keep (default 30 days).
        """
        self.log_dir = Path(log_dir)
        self.level = getattr(logging, level.upper(), logging.INFO)
        self.backup_count = backup_count

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def configure(self) -> None:
        """Configure the logging hierarchy.

        Creates the log directory if it does not exist, attaches three
        rotating file handlers to the root namespace logger, and marks the
        factory as configured.

        Calling this method more than once is safe (subsequent calls are
        no-ops unless you explicitly reset ``_configured``).
        """
        if LoggerFactory._configured:
            return

        self.log_dir.mkdir(parents=True, exist_ok=True)

        root_logger = logging.getLogger(self._root_logger_name)
        root_logger.setLevel(self.level)
        # Prevent double-logging if a parent already has handlers
        root_logger.propagate = False

        formatter = JSONFormatter()

        # execution.log — all levels
        self._attach_handler(
            root_logger,
            self.log_dir / "execution.log",
            level=self.level,
            formatter=formatter,
        )

        # audit.log — INFO and above
        self._attach_handler(
            root_logger,
            self.log_dir / "audit.log",
            level=logging.INFO,
            formatter=formatter,
        )

        # error.log — WARNING and above
        self._attach_handler(
            root_logger,
            self.log_dir / "error.log",
            level=logging.WARNING,
            formatter=formatter,
        )

        LoggerFactory._configured = True

    def reconfigure(self) -> None:
        """Force reconfiguration even if already configured.

        Useful in tests or when log_dir changes at runtime.
        """
        LoggerFactory._configured = False
        # Remove existing handlers from the root namespace logger
        root_logger = logging.getLogger(self._root_logger_name)
        for handler in list(root_logger.handlers):
            handler.close()
            root_logger.removeHandler(handler)
        self.configure()

    @classmethod
    def get_logger(cls, module_name: str) -> logging.Logger:
        """Return a logger for *module_name* under the bigfix_rolesync namespace.

        Args:
            module_name: Short module identifier, e.g. ``"config.loader"``
                         or ``"db.schema"``.  A ``bigfix_rolesync.`` prefix
                         is added automatically.

        Returns:
            A ``logging.Logger`` instance.
        """
        full_name = f"{cls._root_logger_name}.{module_name}"
        return logging.getLogger(full_name)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _attach_handler(
        self,
        logger: logging.Logger,
        log_path: Path,
        level: int,
        formatter: logging.Formatter,
    ) -> None:
        """Create and attach a TimedRotatingFileHandler."""
        handler = logging.handlers.TimedRotatingFileHandler(
            filename=str(log_path),
            when="midnight",
            backupCount=self.backup_count,
            encoding="utf-8",
            utc=True,           # rotate at UTC midnight
        )
        handler.setLevel(level)
        handler.setFormatter(formatter)
        logger.addHandler(handler)
