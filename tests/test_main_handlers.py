"""Tests for the subcommand handlers in bigfix_rolesync.__main__."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from bigfix_rolesync.__main__ import (
    handle_export_audit,
    handle_reset_db,
    handle_run,
    handle_validate,
    main,
)
from bigfix_rolesync.db.connection import open_connection
from bigfix_rolesync.db.schema import initialize_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_args(**kwargs) -> argparse.Namespace:
    defaults = {
        "dry_run": False,
        "run_config": None,
        "config": None,
        "force": False,
        "since": None,
        "role": None,
        "output": None,
    }
    defaults.update(kwargs)
    return argparse.Namespace(**defaults)


# ---------------------------------------------------------------------------
# handle_run
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Minimal BigFixClient.fetch() mock return value for handle_run tests
# ---------------------------------------------------------------------------

import datetime as _datetime

_BF_RECORDS = [
    {
        "computer_id": "11111",
        "computer_name": None,
        "user_name": "jsmith",
        "snapshot_date": _datetime.date.today(),
    },
]

# Minimal Axonious CSV content (one valid row matching _BF_RECORDS[0])
_AX_CSV_CONTENT = (
    "email,firstName,lastName,title,department,adGroups,userId,entraid\n"
    "jsmith@example.com,John,Smith,Engineer,IT,GroupA,jsmith,jsmith@corp\n"
)


def _write_ax_csv(path: Path) -> Path:
    """Write minimal Axonious CSV to *path* and return it."""
    path.write_text(_AX_CSV_CONTENT, encoding="utf-8")
    return path


class TestHandleRun:
    def test_run_with_valid_config_returns_0(
        self,
        temp_config_file: Path,
        temp_db_path: Path,
        temp_log_dir: Path,
        temp_config_dict: dict,
        tmp_path: Path,
    ) -> None:
        # Write a real Axonious CSV so AxoniousParser does not raise
        ax_csv = _write_ax_csv(tmp_path / "axonious.csv")
        import json as _json
        cfg = dict(temp_config_dict)
        cfg["axonious_csv_path"] = str(ax_csv)
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(_json.dumps(cfg), encoding="utf-8")

        args = _make_args(dry_run=False)
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.BigFixClient.fetch",
            return_value=_BF_RECORDS,
        ):
            result = handle_run(args, config_path=cfg_file)
        assert result == 0

    def test_run_dry_run_flag_returns_0(
        self, temp_config_dict: dict, tmp_path: Path
    ) -> None:
        ax_csv = _write_ax_csv(tmp_path / "axonious.csv")
        import json as _json
        cfg = dict(temp_config_dict)
        cfg["axonious_csv_path"] = str(ax_csv)
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(_json.dumps(cfg), encoding="utf-8")

        args = _make_args(dry_run=True)
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.BigFixClient.fetch",
            return_value=_BF_RECORDS,
        ):
            result = handle_run(args, config_path=cfg_file)
        assert result == 0

    def test_run_missing_config_returns_2(self, tmp_path: Path) -> None:
        args = _make_args()
        result = handle_run(args, config_path=tmp_path / "missing.json")
        assert result == 2

    def test_run_config_from_dry_run_in_config(
        self, temp_dir: Path, temp_db_path: Path, tmp_path: Path
    ) -> None:
        """dry_run in config.json is respected."""
        ax_csv = _write_ax_csv(tmp_path / "axonious.csv")
        cfg = {
            "bigfix_api_url": "https://bf.example.com:52311/api",
            "bigfix_api_token": "tok",
            "bigfix_api_username": "svc_account",
            "bigfix_timeout_sec": 10,
            "db_path": str(temp_db_path),
            "log_level": "INFO",
            "log_dir": str(temp_dir / "logs"),
            "dry_run": True,
            "axonious_csv_path": str(ax_csv),
            "ssl_verify": True,
        }
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(json.dumps(cfg), encoding="utf-8")
        args = _make_args()
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.BigFixClient.fetch",
            return_value=_BF_RECORDS,
        ):
            result = handle_run(args, config_path=cfg_file)
        assert result == 0

    def test_run_db_error_returns_1(
        self, temp_config_file: Path
    ) -> None:
        with patch(
            "bigfix_rolesync.__main__.initialize_db",
            side_effect=Exception("DB error"),
        ):
            args = _make_args()
            result = handle_run(args, config_path=temp_config_file)
        assert result == 1


# ---------------------------------------------------------------------------
# handle_validate
# ---------------------------------------------------------------------------

class TestHandleValidate:
    def test_validate_with_missing_config_returns_1(self, tmp_path: Path) -> None:
        args = _make_args()
        result = handle_validate(args, config_path=tmp_path / "missing.json")
        assert result == 1

    def test_validate_returns_0_on_all_pass(
        self, temp_config_file: Path, temp_csv_file: Path, temp_config_dict: dict
    ) -> None:
        """All checks except BigFix connectivity should pass."""
        with patch(
            "bigfix_rolesync.validators.config_validator.socket.create_connection"
        ):
            # Use a config that has the csv path set
            import copy, json as _json
            cfg = copy.deepcopy(temp_config_dict)
            cfg["axonious_csv_path"] = str(temp_csv_file)
            from pathlib import Path as _P
            tmp = temp_config_file.parent / "v_config.json"
            tmp.write_text(_json.dumps(cfg), encoding="utf-8")
            args = _make_args()
            result = handle_validate(args, config_path=tmp)
        assert result == 0

    def test_validate_prints_check_results(
        self, temp_config_file: Path, capsys: pytest.CaptureFixture
    ) -> None:
        args = _make_args()
        handle_validate(args, config_path=temp_config_file)
        captured = capsys.readouterr()
        assert "config" in captured.out.lower()


# ---------------------------------------------------------------------------
# handle_reset_db
# ---------------------------------------------------------------------------

class TestHandleResetDb:
    def test_reset_force_clears_tables(
        self, temp_config_file: Path, temp_db_path: Path
    ) -> None:
        # Insert some data
        with open_connection(temp_db_path) as conn:
            conn.execute(
                "INSERT INTO results (user_name, computer_id, assigned_role) "
                "VALUES ('alice', 'PC001', 'ADMIN')"
            )
            conn.execute(
                "INSERT INTO audit_log (user_name, computer_id, status) "
                "VALUES ('alice', 'PC001', 'SUCCESS')"
            )
            conn.commit()

        args = _make_args(force=True)
        result = handle_reset_db(args, config_path=temp_config_file)
        assert result == 0

        with open_connection(temp_db_path) as conn:
            r_count = conn.execute("SELECT COUNT(*) FROM results").fetchone()[0]
            a_count = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
        assert r_count == 0
        assert a_count == 0

    def test_reset_no_confirm_returns_1(
        self, temp_config_file: Path
    ) -> None:
        args = _make_args(force=False)
        # Simulate user typing "no"
        with patch("bigfix_rolesync.__main__.input", return_value="no"):
            result = handle_reset_db(args, config_path=temp_config_file)
        assert result == 1

    def test_reset_yes_confirm_clears_tables(
        self, temp_config_file: Path, temp_db_path: Path
    ) -> None:
        args = _make_args(force=False)
        with patch("bigfix_rolesync.__main__.input", return_value="yes"):
            result = handle_reset_db(args, config_path=temp_config_file)
        assert result == 0

    def test_reset_missing_config_returns_2(self, tmp_path: Path) -> None:
        args = _make_args(force=True)
        result = handle_reset_db(args, config_path=tmp_path / "missing.json")
        assert result == 2

    def test_reset_db_error_returns_1(
        self, temp_config_file: Path
    ) -> None:
        args = _make_args(force=True)
        with patch(
            "bigfix_rolesync.__main__.open_connection",
            side_effect=Exception("DB error"),
        ):
            result = handle_reset_db(args, config_path=temp_config_file)
        assert result == 1


# ---------------------------------------------------------------------------
# handle_export_audit
# ---------------------------------------------------------------------------

class TestHandleExportAudit:
    def test_export_empty_table_returns_headers(
        self, temp_config_file: Path, capsys: pytest.CaptureFixture
    ) -> None:
        args = _make_args()
        result = handle_export_audit(args, config_path=temp_config_file)
        assert result == 0
        captured = capsys.readouterr()
        assert "timestamp" in captured.out

    def test_export_with_records(
        self, temp_config_file: Path, temp_db_path: Path,
        capsys: pytest.CaptureFixture
    ) -> None:
        with open_connection(temp_db_path) as conn:
            conn.execute(
                "INSERT INTO audit_log (user_name, computer_id, new_role, status) "
                "VALUES ('alice', 'PC001', 'ADMIN', 'SUCCESS')"
            )
            conn.commit()

        args = _make_args()
        result = handle_export_audit(args, config_path=temp_config_file)
        assert result == 0
        captured = capsys.readouterr()
        assert "alice" in captured.out

    def test_export_since_filter(
        self, temp_config_file: Path, temp_db_path: Path,
        capsys: pytest.CaptureFixture
    ) -> None:
        with open_connection(temp_db_path) as conn:
            conn.execute(
                "INSERT INTO audit_log (timestamp, user_name, computer_id, status) "
                "VALUES ('2025-01-01T00:00:00+00:00', 'old_user', 'PC000', 'SUCCESS')"
            )
            conn.execute(
                "INSERT INTO audit_log (timestamp, user_name, computer_id, status) "
                "VALUES ('2026-01-01T00:00:00+00:00', 'new_user', 'PC001', 'SUCCESS')"
            )
            conn.commit()

        args = _make_args(since="2026-01-01")
        result = handle_export_audit(args, config_path=temp_config_file)
        assert result == 0
        captured = capsys.readouterr()
        assert "new_user" in captured.out
        assert "old_user" not in captured.out

    def test_export_role_filter(
        self, temp_config_file: Path, temp_db_path: Path,
        capsys: pytest.CaptureFixture
    ) -> None:
        with open_connection(temp_db_path) as conn:
            conn.execute(
                "INSERT INTO audit_log (user_name, computer_id, new_role, status) "
                "VALUES ('alice', 'PC001', 'ADMIN', 'SUCCESS')"
            )
            conn.execute(
                "INSERT INTO audit_log (user_name, computer_id, new_role, status) "
                "VALUES ('bob', 'PC002', 'USER', 'SUCCESS')"
            )
            conn.commit()

        args = _make_args(role="ADMIN")
        result = handle_export_audit(args, config_path=temp_config_file)
        assert result == 0
        captured = capsys.readouterr()
        assert "alice" in captured.out
        assert "bob" not in captured.out

    def test_export_to_file(
        self, temp_config_file: Path, temp_db_path: Path, tmp_path: Path
    ) -> None:
        with open_connection(temp_db_path) as conn:
            conn.execute(
                "INSERT INTO audit_log (user_name, computer_id, new_role, status) "
                "VALUES ('carol', 'PC003', 'ADMIN', 'SUCCESS')"
            )
            conn.commit()

        output_file = str(tmp_path / "output.csv")
        args = _make_args(output=output_file)
        result = handle_export_audit(args, config_path=temp_config_file)
        assert result == 0
        content = Path(output_file).read_text(encoding="utf-8")
        assert "carol" in content

    def test_export_missing_config_returns_2(self, tmp_path: Path) -> None:
        args = _make_args()
        result = handle_export_audit(args, config_path=tmp_path / "missing.json")
        assert result == 2

    def test_export_db_error_returns_1(
        self, temp_config_file: Path
    ) -> None:
        args = _make_args()
        with patch(
            "bigfix_rolesync.__main__.open_connection",
            side_effect=Exception("DB error"),
        ):
            result = handle_export_audit(args, config_path=temp_config_file)
        assert result == 1


# ---------------------------------------------------------------------------
# main()
# ---------------------------------------------------------------------------

class TestMain:
    def test_main_run_exits_cleanly(
        self, temp_config_dict: dict, tmp_path: Path
    ) -> None:
        ax_csv = _write_ax_csv(tmp_path / "axonious.csv")
        cfg = dict(temp_config_dict)
        cfg["axonious_csv_path"] = str(ax_csv)
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(json.dumps(cfg), encoding="utf-8")
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.BigFixClient.fetch",
            return_value=_BF_RECORDS,
        ):
            result = main(["--config", str(cfg_file), "run"])
        assert result == 0

    def test_main_validate_with_missing_config(self, tmp_path: Path) -> None:
        result = main(["--config", str(tmp_path / "missing.json"), "validate"])
        assert result == 1

    def test_main_reset_no_confirm(self, temp_config_file: Path) -> None:
        with patch("bigfix_rolesync.__main__.input", return_value="no"):
            result = main(["reset-db"])
        # Config not found at default location — returns 2
        assert result in (1, 2)

    def test_main_run_subcommand_config_flag(
        self, temp_config_dict: dict, tmp_path: Path
    ) -> None:
        ax_csv = _write_ax_csv(tmp_path / "axonious.csv")
        cfg = dict(temp_config_dict)
        cfg["axonious_csv_path"] = str(ax_csv)
        cfg_file = tmp_path / "config.json"
        cfg_file.write_text(json.dumps(cfg), encoding="utf-8")
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.BigFixClient.fetch",
            return_value=_BF_RECORDS,
        ):
            result = main(["run", "--config", str(cfg_file)])
        assert result == 0
