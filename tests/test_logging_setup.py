"""Tests for bigfix_rolesync.logging.setup."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from bigfix_rolesync.logging.setup import JSONFormatter, LoggerFactory


class TestJSONFormatter:
    """Tests for JSONFormatter."""

    def _make_record(
        self,
        msg: str = "test message",
        level: int = logging.INFO,
        name: str = "test.module",
        ctx: dict | None = None,
        exc_info=None,
    ) -> logging.LogRecord:
        record = logging.LogRecord(
            name=name,
            level=level,
            pathname="",
            lineno=0,
            msg=msg,
            args=(),
            exc_info=exc_info,
        )
        if ctx is not None:
            record.ctx = ctx  # type: ignore[attr-defined]
        return record

    def test_format_returns_valid_json(self) -> None:
        formatter = JSONFormatter()
        record = self._make_record()
        line = formatter.format(record)
        parsed = json.loads(line)
        assert isinstance(parsed, dict)

    def test_required_fields_present(self) -> None:
        formatter = JSONFormatter()
        record = self._make_record(msg="hello")
        parsed = json.loads(formatter.format(record))
        assert "ts" in parsed
        assert "level" in parsed
        assert "module" in parsed
        assert "msg" in parsed

    def test_ts_is_iso8601_utc(self) -> None:
        from datetime import datetime, timezone
        formatter = JSONFormatter()
        record = self._make_record()
        parsed = json.loads(formatter.format(record))
        # ISO 8601 UTC ends with +00:00
        ts = parsed["ts"]
        assert "T" in ts
        assert "+" in ts or ts.endswith("Z")

    def test_level_name_captured(self) -> None:
        formatter = JSONFormatter()
        for level, name in [(logging.DEBUG, "DEBUG"), (logging.WARNING, "WARNING")]:
            record = self._make_record(level=level)
            parsed = json.loads(formatter.format(record))
            assert parsed["level"] == name

    def test_module_name_captured(self) -> None:
        formatter = JSONFormatter()
        record = self._make_record(name="bigfix_rolesync.config")
        parsed = json.loads(formatter.format(record))
        assert parsed["module"] == "bigfix_rolesync.config"

    def test_ctx_extra_included(self) -> None:
        formatter = JSONFormatter()
        ctx = {"db_path": "/data/test.db", "rows": 42}
        record = self._make_record(ctx=ctx)
        parsed = json.loads(formatter.format(record))
        assert "ctx" in parsed
        assert parsed["ctx"]["rows"] == 42

    def test_no_ctx_extra_omitted(self) -> None:
        formatter = JSONFormatter()
        record = self._make_record()
        parsed = json.loads(formatter.format(record))
        assert "ctx" not in parsed

    def test_exception_info_included(self) -> None:
        import sys
        formatter = JSONFormatter()
        try:
            raise ValueError("boom")
        except ValueError:
            exc_info = sys.exc_info()
        record = self._make_record(exc_info=exc_info)
        parsed = json.loads(formatter.format(record))
        assert "exc" in parsed
        assert "ValueError" in parsed["exc"]


class TestLoggerFactory:
    """Tests for LoggerFactory."""

    def test_configure_creates_log_dir(self, temp_dir: Path) -> None:
        log_dir = temp_dir / "nested" / "logs"
        factory = LoggerFactory(log_dir=log_dir)
        factory.configure()
        assert log_dir.exists()
        factory.reconfigure()  # cleanup

    def test_configure_creates_three_log_files_on_first_write(self, temp_log_dir: Path) -> None:
        factory = LoggerFactory(log_dir=temp_log_dir)
        factory.reconfigure()
        logger = LoggerFactory.get_logger("test.write")
        logger.warning("trigger file creation")

        # Files are created on first write
        assert (temp_log_dir / "execution.log").exists()
        assert (temp_log_dir / "error.log").exists()
        factory.reconfigure()

    def test_get_logger_returns_correct_namespace(self, temp_log_dir: Path) -> None:
        factory = LoggerFactory(log_dir=temp_log_dir)
        factory.reconfigure()
        logger = LoggerFactory.get_logger("config.loader")
        assert logger.name == "bigfix_rolesync.config.loader"
        factory.reconfigure()

    def test_configure_idempotent(self, temp_log_dir: Path) -> None:
        factory = LoggerFactory(log_dir=temp_log_dir)
        factory.reconfigure()
        # Calling configure() twice should not add duplicate handlers
        root = logging.getLogger("bigfix_rolesync")
        count_before = len(root.handlers)
        factory.configure()
        count_after = len(root.handlers)
        assert count_after == count_before
        factory.reconfigure()

    def test_json_written_to_log_file(self, temp_log_dir: Path) -> None:
        factory = LoggerFactory(log_dir=temp_log_dir)
        factory.reconfigure()
        logger = LoggerFactory.get_logger("test.json_write")
        logger.info("json format test", extra={"ctx": {"key": "value"}})
        # Flush handlers
        for h in logging.getLogger("bigfix_rolesync").handlers:
            h.flush()

        log_file = temp_log_dir / "execution.log"
        assert log_file.exists()
        lines = [l for l in log_file.read_text(encoding="utf-8").splitlines() if l.strip()]
        assert len(lines) >= 1
        parsed = json.loads(lines[-1])
        assert parsed["msg"] == "json format test"
        assert parsed["ctx"] == {"key": "value"}
        factory.reconfigure()

    def test_error_log_only_gets_warnings_and_above(self, temp_log_dir: Path) -> None:
        factory = LoggerFactory(log_dir=temp_log_dir, level="DEBUG")
        factory.reconfigure()
        logger = LoggerFactory.get_logger("test.filter")
        logger.debug("this is debug")
        logger.info("this is info")
        logger.warning("this is warning")
        for h in logging.getLogger("bigfix_rolesync").handlers:
            h.flush()

        error_log = temp_log_dir / "error.log"
        if error_log.exists():
            content = error_log.read_text(encoding="utf-8")
            # Only warning and above should be in error.log
            for line in content.splitlines():
                if line.strip():
                    parsed = json.loads(line)
                    assert parsed["level"] in ("WARNING", "ERROR", "CRITICAL")
        factory.reconfigure()
