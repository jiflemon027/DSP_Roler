"""Tests for bigfix_rolesync.validators.config_validator."""

from __future__ import annotations

import json
import socket
from pathlib import Path
from unittest.mock import patch

import pytest

from bigfix_rolesync.validators.config_validator import ConfigValidator


class TestCheckConfig:
    """Tests for ConfigValidator.check_config()."""

    def test_valid_config_passes(self, temp_config_file: Path) -> None:
        v = ConfigValidator(config_path=temp_config_file)
        success, msg = v.check_config()
        assert success is True
        assert "OK" in msg

    def test_missing_config_fails(self, tmp_path: Path) -> None:
        v = ConfigValidator(config_path=tmp_path / "missing.json")
        success, msg = v.check_config()
        assert success is False
        assert "invalid" in msg.lower() or "not found" in msg.lower()

    def test_invalid_json_fails(self, tmp_path: Path) -> None:
        bad = tmp_path / "config.json"
        bad.write_text("{bad json}", encoding="utf-8")
        v = ConfigValidator(config_path=bad)
        success, msg = v.check_config()
        assert success is False

    def test_missing_required_fields_fails(self, tmp_path: Path) -> None:
        p = tmp_path / "config.json"
        p.write_text(json.dumps({"bigfix_api_url": "http://x"}), encoding="utf-8")
        v = ConfigValidator(config_path=p)
        success, msg = v.check_config()
        assert success is False


class TestCheckDb:
    """Tests for ConfigValidator.check_db()."""

    def test_existing_db_passes(
        self, temp_config_file: Path, temp_db_path: Path, temp_config_dict: dict
    ) -> None:
        v = ConfigValidator(config=temp_config_dict)
        v._loaded = True
        success, msg = v.check_db()
        assert success is True

    def test_writable_directory_passes(self, tmp_path: Path) -> None:
        cfg = {
            "db_path": str(tmp_path / "new_sub" / "test.db"),
            "log_level": "INFO",
            "log_dir": "logs",
        }
        v = ConfigValidator(config=cfg)
        v._loaded = True
        success, msg = v.check_db()
        assert success is True

    def test_no_config_returns_false(self) -> None:
        v = ConfigValidator()
        success, msg = v.check_db()
        assert success is False
        assert "config not loaded" in msg.lower()


class TestCheckCsvPath:
    """Tests for ConfigValidator.check_csv_path()."""

    def test_existing_csv_passes(
        self, temp_config_dict: dict, temp_csv_file: Path
    ) -> None:
        cfg = temp_config_dict.copy()
        cfg["axonious_csv_path"] = str(temp_csv_file)
        v = ConfigValidator(config=cfg)
        v._loaded = True
        success, msg = v.check_csv_path()
        assert success is True

    def test_missing_csv_fails(self, temp_config_dict: dict, tmp_path: Path) -> None:
        cfg = temp_config_dict.copy()
        cfg["axonious_csv_path"] = str(tmp_path / "nonexistent.csv")
        v = ConfigValidator(config=cfg)
        v._loaded = True
        success, msg = v.check_csv_path()
        assert success is False
        assert "not found" in msg.lower()

    def test_empty_csv_path_fails(self, temp_config_dict: dict) -> None:
        cfg = temp_config_dict.copy()
        cfg["axonious_csv_path"] = ""
        v = ConfigValidator(config=cfg)
        v._loaded = True
        success, msg = v.check_csv_path()
        assert success is False

    def test_no_config_returns_false(self) -> None:
        v = ConfigValidator()
        success, msg = v.check_csv_path()
        assert success is False


class TestCheckBigfixConnectivity:
    """Tests for ConfigValidator.check_bigfix_connectivity()."""

    def test_unreachable_host_fails(self, temp_config_dict: dict) -> None:
        cfg = temp_config_dict.copy()
        cfg["bigfix_api_url"] = "https://192.0.2.1:52311/api"  # TEST-NET — not routable
        cfg["bigfix_timeout_sec"] = 2
        v = ConfigValidator(config=cfg)
        v._loaded = True
        success, msg = v.check_bigfix_connectivity()
        assert success is False
        assert "unreachable" in msg.lower()

    def test_reachable_host_passes(self, temp_config_dict: dict) -> None:
        cfg = temp_config_dict.copy()
        # Mock socket.create_connection to succeed
        with patch("bigfix_rolesync.validators.config_validator.socket.create_connection"):
            v = ConfigValidator(config=cfg)
            v._loaded = True
            success, msg = v.check_bigfix_connectivity()
        assert success is True

    def test_invalid_url_fails(self, temp_config_dict: dict) -> None:
        cfg = temp_config_dict.copy()
        cfg["bigfix_api_url"] = "not-a-url"
        v = ConfigValidator(config=cfg)
        v._loaded = True
        success, msg = v.check_bigfix_connectivity()
        # No hostname in URL — should fail gracefully
        assert success is False

    def test_no_config_returns_false(self) -> None:
        v = ConfigValidator()
        success, msg = v.check_bigfix_connectivity()
        assert success is False


class TestRunAllChecks:
    """Tests for ConfigValidator.run_all_checks()."""

    def test_returns_list_of_tuples(
        self, temp_config_file: Path, temp_csv_file: Path
    ) -> None:
        v = ConfigValidator(config_path=temp_config_file)
        results = v.run_all_checks()
        assert isinstance(results, list)
        assert len(results) == 4
        for name, success, msg in results:
            assert isinstance(name, str)
            assert isinstance(success, bool)
            assert isinstance(msg, str)

    def test_check_names_present(self, temp_config_file: Path) -> None:
        v = ConfigValidator(config_path=temp_config_file)
        results = v.run_all_checks()
        names = [r[0] for r in results]
        assert "config" in names
        assert "db" in names
        assert "csv_path" in names
        assert "bigfix_connectivity" in names
