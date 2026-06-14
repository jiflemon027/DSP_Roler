"""Tests for bigfix_rolesync.config.loader."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from bigfix_rolesync.config.loader import ConfigLoader, ConfigError, _SENSITIVE_FIELDS


class TestConfigLoaderLoad:
    """Tests for ConfigLoader.load()."""

    def test_load_valid_config(self, temp_config_file: Path, temp_config_dict: dict) -> None:
        loader = ConfigLoader()
        config = loader.load(temp_config_file)
        assert config["bigfix_api_url"] == temp_config_dict["bigfix_api_url"]
        assert config["log_level"] == "INFO"
        assert config["dry_run"] is False

    def test_load_missing_file_raises_config_error(self, tmp_path: Path) -> None:
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(tmp_path / "nonexistent.json")
        assert "not found" in str(exc_info.value).lower()

    def test_load_invalid_json_raises_config_error(self, tmp_path: Path) -> None:
        bad_json = tmp_path / "config.json"
        bad_json.write_text("{not valid json}", encoding="utf-8")
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(bad_json)
        assert "not valid json" in str(exc_info.value).lower()

    def test_load_non_object_raises_config_error(self, tmp_path: Path) -> None:
        bad_json = tmp_path / "config.json"
        bad_json.write_text("[1, 2, 3]", encoding="utf-8")
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(bad_json)
        assert "json object" in str(exc_info.value).lower()


class TestConfigValidation:
    """Tests for validation: missing fields, type errors, value errors."""

    def _make_config(self, tmp_path: Path, overrides: dict) -> Path:
        from tests.conftest import VALID_CONFIG
        cfg = VALID_CONFIG.copy()
        cfg.update(overrides)
        p = tmp_path / "config.json"
        p.write_text(json.dumps(cfg), encoding="utf-8")
        return p

    def test_missing_single_field_collected(self, tmp_path: Path) -> None:
        cfg = {"bigfix_api_url": "http://x:52311/api"}  # missing most fields
        p = tmp_path / "config.json"
        p.write_text(json.dumps(cfg), encoding="utf-8")
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        # Should report all missing fields
        assert "missing" in str(exc_info.value).lower()
        err = exc_info.value
        assert len(err.errors) >= 1

    def test_all_errors_collected_at_once(self, tmp_path: Path) -> None:
        """D-06: all errors are reported together, not one-by-one."""
        cfg = {}  # totally empty
        p = tmp_path / "config.json"
        p.write_text(json.dumps(cfg), encoding="utf-8")
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        # Should have exactly 1 error (missing fields) grouping all fields
        assert exc_info.value.errors

    def test_type_error_numeric_timeout(self, tmp_path: Path) -> None:
        p = self._make_config(tmp_path, {"bigfix_timeout_sec": "thirty"})
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        assert any("bigfix_timeout_sec" in e for e in exc_info.value.errors)

    def test_type_error_dry_run_must_be_bool(self, tmp_path: Path) -> None:
        p = self._make_config(tmp_path, {"dry_run": "yes"})
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        assert any("dry_run" in e for e in exc_info.value.errors)

    def test_invalid_log_level(self, tmp_path: Path) -> None:
        p = self._make_config(tmp_path, {"log_level": "VERBOSE"})
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        assert any("log_level" in e for e in exc_info.value.errors)

    def test_zero_timeout_fails_validation(self, tmp_path: Path) -> None:
        p = self._make_config(tmp_path, {"bigfix_timeout_sec": 0})
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        assert any("bigfix_timeout_sec" in e for e in exc_info.value.errors)

    def test_negative_timeout_fails_validation(self, tmp_path: Path) -> None:
        p = self._make_config(tmp_path, {"bigfix_timeout_sec": -5})
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        assert any("bigfix_timeout_sec" in e for e in exc_info.value.errors)


class TestPhase2RequiredFields:
    """Tests for Phase 2 additions: axonious_csv_path, ssl_verify, bigfix_api_username (D-09).

    bigfix_api_username is the plain Windows service account name — NOT sensitive.
    No env-var override exists for bigfix_api_username (config.json only, D-09).
    """

    def _make_config(self, tmp_path: Path, overrides: dict) -> Path:
        from tests.conftest import VALID_CONFIG
        cfg = VALID_CONFIG.copy()
        cfg.update(overrides)
        p = tmp_path / "config.json"
        p.write_text(json.dumps(cfg), encoding="utf-8")
        return p

    def _make_config_without(self, tmp_path: Path, remove_key: str) -> Path:
        from tests.conftest import VALID_CONFIG
        cfg = VALID_CONFIG.copy()
        cfg.pop(remove_key, None)
        p = tmp_path / "config.json"
        p.write_text(json.dumps(cfg), encoding="utf-8")
        return p

    def test_missing_axonious_csv_path_raises(self, tmp_path: Path) -> None:
        """A config missing axonious_csv_path must raise ConfigError."""
        p = self._make_config_without(tmp_path, "axonious_csv_path")
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        assert any("axonious_csv_path" in e for e in exc_info.value.errors)

    def test_missing_ssl_verify_raises(self, tmp_path: Path) -> None:
        """A config missing ssl_verify must raise ConfigError."""
        p = self._make_config_without(tmp_path, "ssl_verify")
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        assert any("ssl_verify" in e for e in exc_info.value.errors)

    def test_missing_bigfix_api_username_raises(self, tmp_path: Path) -> None:
        """A config missing bigfix_api_username must raise ConfigError."""
        p = self._make_config_without(tmp_path, "bigfix_api_username")
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        assert any("bigfix_api_username" in e for e in exc_info.value.errors)

    def test_ssl_verify_must_be_bool(self, tmp_path: Path) -> None:
        """ssl_verify of a non-bool type must produce a type-mismatch error."""
        p = self._make_config(tmp_path, {"ssl_verify": "true"})
        loader = ConfigLoader()
        with pytest.raises(ConfigError) as exc_info:
            loader.load(p)
        assert any("ssl_verify" in e for e in exc_info.value.errors)
        assert any("bool" in e for e in exc_info.value.errors)

    def test_safe_repr_does_not_redact_bigfix_api_username(self, tmp_path: Path) -> None:
        """bigfix_api_username is NOT sensitive — safe_repr must return it unredacted (D-09)."""
        from tests.conftest import VALID_CONFIG
        loader = ConfigLoader()
        safe = loader.safe_repr(VALID_CONFIG)
        assert safe["bigfix_api_username"] == "svc_bigfix_rolesync"
        assert safe["axonious_csv_path"] == "data/axonious.csv"
        assert safe["bigfix_api_token"] == "***REDACTED***"

    def test_valid_config_with_all_three_new_fields_loads(self, tmp_path: Path) -> None:
        """A fully-populated valid config including the three new fields loads without error."""
        p = self._make_config(tmp_path, {})  # VALID_CONFIG already has all three
        loader = ConfigLoader()
        config = loader.load(p)
        assert config["axonious_csv_path"] == "data/axonious.csv"
        assert config["ssl_verify"] is True
        assert config["bigfix_api_username"] == "svc_bigfix_rolesync"


class TestEnvOverride:
    """Tests for environment variable override (D-05)."""

    def test_bigfix_token_override(
        self, temp_config_file: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BIGFIX_TOKEN", "env_token_value")
        loader = ConfigLoader()
        config = loader.load(temp_config_file)
        assert config["bigfix_api_token"] == "env_token_value"

    def test_bigfix_db_path_override(
        self, temp_config_file: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BIGFIX_DB_PATH", "/override/path/rolesync.db")
        loader = ConfigLoader()
        config = loader.load(temp_config_file)
        assert config["db_path"] == "/override/path/rolesync.db"

    def test_env_wins_over_config(
        self, temp_config_file: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BIGFIX_TOKEN", "env_wins")
        loader = ConfigLoader()
        config = loader.load(temp_config_file)
        assert config["bigfix_api_token"] == "env_wins"

    def test_empty_env_does_not_override(
        self, temp_config_file: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BIGFIX_TOKEN", "")
        loader = ConfigLoader()
        config = loader.load(temp_config_file)
        # Empty string does not override (falsy)
        assert config["bigfix_api_token"] == "supersecrettoken"


class TestSafeRepr:
    """Tests for safe_repr — sensitive fields must be redacted."""

    def test_api_token_is_redacted(self, temp_config_dict: dict) -> None:
        loader = ConfigLoader()
        safe = loader.safe_repr(temp_config_dict)
        assert safe["bigfix_api_token"] == "***REDACTED***"

    def test_non_sensitive_fields_unchanged(self, temp_config_dict: dict) -> None:
        loader = ConfigLoader()
        safe = loader.safe_repr(temp_config_dict)
        assert safe["bigfix_api_url"] == temp_config_dict["bigfix_api_url"]
        assert safe["log_level"] == "INFO"

    def test_all_sensitive_fields_redacted(self, temp_config_dict: dict) -> None:
        loader = ConfigLoader()
        safe = loader.safe_repr(temp_config_dict)
        for field in _SENSITIVE_FIELDS:
            if field in safe:
                assert safe[field] == "***REDACTED***"
