"""Configuration loader for BigFix-RoleSync.

Reads config.json, applies environment variable overrides, and validates all
fields in a single pass — reporting every error at once (D-06).

Design decisions (from CONTEXT.md):
  D-04  Config at config/config.json relative to project root
  D-05  Env var override: os.getenv('BIGFIX_TOKEN') or config_dict['bigfix_api_token']
  D-06  Collect ALL errors, report together
  D-09  Phase 2 additions: axonious_csv_path (str), ssl_verify (bool),
        bigfix_api_username (str — plain service account name, NOT sensitive,
        no env-var override, must not appear in _SENSITIVE_FIELDS)
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class ConfigError(Exception):
    """Raised when one or more configuration problems are detected.

    The ``errors`` attribute holds every problem found so the operator can fix
    them all in one edit.
    """

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("ConfigError: " + "; ".join(errors))


# ---------------------------------------------------------------------------
# Required fields and their expected types
# ---------------------------------------------------------------------------

_REQUIRED_FIELDS: dict[str, type | tuple[type, ...]] = {
    "bigfix_api_url": str,
    "bigfix_api_token": str,
    "bigfix_timeout_sec": (int, float),
    "db_path": str,
    "log_level": str,
    "log_dir": str,
    "dry_run": bool,
    # Phase 2 additions (D-09) — required for data ingestion pipelines.
    # axonious_csv_path: path to the daily Axonious CSV export.
    # ssl_verify: bool — True by default; operators with self-signed certs set False.
    # bigfix_api_username: plain Windows service account name for HTTP Basic Auth (D-02).
    #   NOT in _SENSITIVE_FIELDS (plain account name, not a secret); no env-var override.
    "axonious_csv_path": str,
    "ssl_verify": bool,
    "bigfix_api_username": str,
}

_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

# Fields that must NEVER be printed or logged
_SENSITIVE_FIELDS = {"bigfix_api_token"}

# Environment variable overrides (env_var_name -> config field)
_ENV_OVERRIDES: dict[str, str] = {
    "BIGFIX_TOKEN": "bigfix_api_token",
    "BIGFIX_DB_PATH": "db_path",
}


# ---------------------------------------------------------------------------
# ConfigLoader
# ---------------------------------------------------------------------------

class ConfigLoader:
    """Loads, validates, and exposes the application configuration.

    Usage::

        loader = ConfigLoader()
        config = loader.load()          # loads from default path
        config = loader.load(path)      # loads from explicit path

    The returned dict contains all required keys plus any extras present in
    the JSON file.  Sensitive fields are present in the dict but are never
    written to logs by this class.
    """

    def __init__(self, project_root: Path | None = None) -> None:
        """
        Args:
            project_root: Root directory of the project.  Defaults to the
                          directory three levels above this file
                          (src/bigfix_rolesync/config/loader.py -> project root).
        """
        if project_root is None:
            # src/bigfix_rolesync/config/loader.py -> src/bigfix_rolesync/config/
            #   -> src/bigfix_rolesync/ -> src/ -> project root
            self._root = Path(__file__).resolve().parent.parent.parent.parent
        else:
            self._root = Path(project_root).resolve()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load(self, path: str | Path | None = None) -> dict[str, Any]:
        """Load, validate, and return the configuration dictionary.

        Args:
            path: Path to config.json.  Defaults to
                  ``<project_root>/config/config.json``.

        Returns:
            Dictionary with all configuration values.  Environment variable
            overrides have already been applied.

        Raises:
            ConfigError: If the file is missing, unparseable, or any
                         validation errors are found.
        """
        config_path = Path(path) if path else self._root / "config" / "config.json"

        # 1. Read & parse
        raw = self._read_file(config_path)

        # 2. Apply env overrides
        self._apply_env_overrides(raw)

        # 3. Validate (collect all errors)
        errors = self._validate(raw)
        if errors:
            raise ConfigError(errors)

        return raw

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _read_file(path: Path) -> dict[str, Any]:
        """Read and JSON-parse the config file.

        Raises:
            ConfigError: If the file is missing or not valid JSON.
        """
        if not path.exists():
            raise ConfigError([f"Config file not found: {path}"])
        try:
            with path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ConfigError([f"Config file is not valid JSON: {exc}"]) from exc
        if not isinstance(data, dict):
            raise ConfigError(["Config file must contain a JSON object at the top level"])
        return data

    @staticmethod
    def _apply_env_overrides(config: dict[str, Any]) -> None:
        """Apply environment variable overrides in-place (D-05).

        Env var wins if set and non-empty.
        """
        for env_var, field in _ENV_OVERRIDES.items():
            value = os.getenv(env_var)
            if value:
                config[field] = value

    @staticmethod
    def _validate(config: dict[str, Any]) -> list[str]:
        """Validate all required fields.  Returns list of error strings (D-06)."""
        errors: list[str] = []

        # Check missing fields
        missing = [f for f in _REQUIRED_FIELDS if f not in config]
        if missing:
            errors.append(f"Missing required fields: {missing}")

        # Type-check fields that are present
        for field, expected_type in _REQUIRED_FIELDS.items():
            if field not in config:
                continue  # already reported as missing
            value = config[field]
            if not isinstance(value, expected_type):
                actual = type(value).__name__
                if isinstance(expected_type, tuple):
                    expected_name = " or ".join(t.__name__ for t in expected_type)
                else:
                    expected_name = expected_type.__name__
                errors.append(
                    f"Field '{field}' must be {expected_name}, got {actual}"
                )

        # Log level must be valid
        if "log_level" in config and isinstance(config["log_level"], str):
            if config["log_level"].upper() not in _VALID_LOG_LEVELS:
                errors.append(
                    f"Field 'log_level' must be one of {sorted(_VALID_LOG_LEVELS)}, "
                    f"got '{config['log_level']}'"
                )

        # Numeric range checks
        if "bigfix_timeout_sec" in config:
            timeout = config["bigfix_timeout_sec"]
            if isinstance(timeout, (int, float)) and timeout <= 0:
                errors.append("Field 'bigfix_timeout_sec' must be > 0")

        return errors

    def safe_repr(self, config: dict[str, Any]) -> dict[str, Any]:
        """Return a copy of config with sensitive fields redacted.

        Use this when you need to log or display configuration values.
        """
        return {
            k: "***REDACTED***" if k in _SENSITIVE_FIELDS else v
            for k, v in config.items()
        }
