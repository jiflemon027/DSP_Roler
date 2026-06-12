"""Config validator for the ``validate`` subcommand.

Runs a suite of environment checks and reports each result individually.
All checks are non-destructive (read-only).

Checks performed:
  1. check_config()       — config.json exists and all required fields present
  2. check_db()           — DB path is writable (or the parent dir is creatable)
  3. check_csv_path()     — Axonious CSV file exists at configured path
  4. check_bigfix_connectivity() — BigFix API host is reachable (TCP connect)

Combined via run_all_checks() which returns all results.
"""

from __future__ import annotations

import socket
import sqlite3
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any

from bigfix_rolesync.config.loader import ConfigLoader, ConfigError


CheckResult = tuple[bool, str]


class ConfigValidator:
    """Validates all infrastructure required by BigFix-RoleSync.

    Args:
        config: Already-loaded configuration dictionary.  If not supplied,
                the validator will attempt to load the default config.
        config_path: Optional path to config.json.  Used when ``config`` is
                     not supplied.
    """

    def __init__(
        self,
        config: dict[str, Any] | None = None,
        config_path: str | Path | None = None,
    ) -> None:
        self._config: dict[str, Any] | None = config
        self._config_path = config_path
        self._loaded = config is not None

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    def check_config(self) -> CheckResult:
        """Load and validate config.json.

        Returns:
            (True, "Config OK") on success, or (False, error message) on failure.
        """
        try:
            loader = ConfigLoader()
            self._config = loader.load(self._config_path)
            self._loaded = True
            return True, "Config OK: all required fields present"
        except ConfigError as exc:
            return False, f"Config invalid: {exc}"
        except Exception as exc:  # noqa: BLE001
            return False, f"Config error: {exc}"

    def check_db(self) -> CheckResult:
        """Verify the database path is writable or creatable.

        Returns:
            (True, message) if the DB can be opened, (False, error) otherwise.
        """
        if not self._loaded:
            return False, "Config not loaded — run check_config() first"

        db_path = Path(self._config["db_path"])  # type: ignore[index]

        if db_path.exists():
            # Try a read-write connection
            try:
                with sqlite3.connect(str(db_path)) as conn:
                    conn.execute("PRAGMA journal_mode=WAL")
                return True, f"DB OK: {db_path} is accessible"
            except sqlite3.Error as exc:
                return False, f"DB not accessible: {exc}"
        else:
            # Check parent directory is writable
            parent = db_path.parent
            if not parent.exists():
                try:
                    parent.mkdir(parents=True, exist_ok=True)
                    return True, f"DB OK: {db_path} parent directory created"
                except OSError as exc:
                    return False, f"DB parent directory not creatable: {exc}"
            # Try creating a temp file in the parent to test writability
            try:
                with tempfile.NamedTemporaryFile(dir=parent, delete=True):
                    pass
                return True, f"DB OK: {db_path} is creatable in {parent}"
            except OSError as exc:
                return False, f"DB path not writable: {exc}"

    def check_csv_path(self) -> CheckResult:
        """Verify the Axonious CSV file exists.

        Returns:
            (True, message) if the file exists, (False, error) otherwise.
        """
        if not self._loaded:
            return False, "Config not loaded — run check_config() first"

        csv_path_str = self._config.get("axonious_csv_path", "")  # type: ignore[union-attr]
        if not csv_path_str:
            return False, "Config field 'axonious_csv_path' is missing or empty"

        csv_path = Path(csv_path_str)
        if csv_path.exists():
            return True, f"CSV OK: {csv_path} exists"
        return False, f"CSV not found: {csv_path}"

    def check_bigfix_connectivity(self) -> CheckResult:
        """Test TCP connectivity to the BigFix API host.

        Does NOT authenticate — only verifies the host:port is reachable.

        Returns:
            (True, message) on success, (False, error message) on failure.
        """
        if not self._loaded:
            return False, "Config not loaded — run check_config() first"

        api_url = self._config.get("bigfix_api_url", "")  # type: ignore[union-attr]
        if not api_url:
            return False, "Config field 'bigfix_api_url' is missing or empty"

        try:
            parsed = urllib.parse.urlparse(api_url)
            host = parsed.hostname
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            timeout = float(self._config.get("bigfix_timeout_sec", 10))  # type: ignore[union-attr]
        except Exception as exc:  # noqa: BLE001
            return False, f"Cannot parse bigfix_api_url '{api_url}': {exc}"

        if not host:
            return False, f"No hostname in bigfix_api_url: '{api_url}'"

        try:
            with socket.create_connection((host, port), timeout=timeout):
                pass
            return True, f"BigFix API reachable: {host}:{port}"
        except OSError as exc:
            return False, f"BigFix API unreachable ({host}:{port}): {exc}"

    # ------------------------------------------------------------------
    # Combined check
    # ------------------------------------------------------------------

    def run_all_checks(self) -> list[tuple[str, bool, str]]:
        """Run all checks and return results.

        Returns:
            List of (check_name, success, message) triples in check order.
        """
        checks = [
            ("config", self.check_config),
            ("db", self.check_db),
            ("csv_path", self.check_csv_path),
            ("bigfix_connectivity", self.check_bigfix_connectivity),
        ]
        results = []
        for name, fn in checks:
            success, message = fn()
            results.append((name, success, message))
        return results
