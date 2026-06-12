"""Tests for bigfix_rolesync.cli.parser."""

from __future__ import annotations

import pytest

from bigfix_rolesync.cli.parser import parse_args


class TestParseArgs:
    """Tests for parse_args()."""

    def test_run_subcommand_parses(self) -> None:
        args = parse_args(["run"])
        assert args.command == "run"
        assert args.dry_run is False

    def test_run_dry_run_flag(self) -> None:
        args = parse_args(["run", "--dry-run"])
        assert args.dry_run is True

    def test_run_config_flag(self) -> None:
        args = parse_args(["run", "--config", "/path/to/config.json"])
        assert args.run_config == "/path/to/config.json"

    def test_validate_subcommand_parses(self) -> None:
        args = parse_args(["validate"])
        assert args.command == "validate"

    def test_reset_db_subcommand_parses(self) -> None:
        args = parse_args(["reset-db"])
        assert args.command == "reset-db"
        assert args.force is False

    def test_reset_db_force_flag(self) -> None:
        args = parse_args(["reset-db", "--force"])
        assert args.force is True

    def test_export_audit_subcommand_parses(self) -> None:
        args = parse_args(["export-audit"])
        assert args.command == "export-audit"
        assert args.since is None
        assert args.role is None
        assert args.output is None

    def test_export_audit_since_filter(self) -> None:
        args = parse_args(["export-audit", "--since", "2026-01-01"])
        assert args.since == "2026-01-01"

    def test_export_audit_role_filter(self) -> None:
        args = parse_args(["export-audit", "--role", "ADMIN"])
        assert args.role == "ADMIN"

    def test_export_audit_output_file(self) -> None:
        args = parse_args(["export-audit", "--output", "audit.csv"])
        assert args.output == "audit.csv"

    def test_global_config_flag(self) -> None:
        args = parse_args(["--config", "/global/config.json", "run"])
        assert args.config == "/global/config.json"

    def test_func_attribute_set_on_run(self) -> None:
        args = parse_args(["run"])
        assert callable(args.func)

    def test_func_attribute_set_on_validate(self) -> None:
        args = parse_args(["validate"])
        assert callable(args.func)

    def test_func_attribute_set_on_reset_db(self) -> None:
        args = parse_args(["reset-db"])
        assert callable(args.func)

    def test_func_attribute_set_on_export_audit(self) -> None:
        args = parse_args(["export-audit"])
        assert callable(args.func)

    def test_no_subcommand_raises_system_exit(self) -> None:
        with pytest.raises(SystemExit):
            parse_args([])

    def test_version_flag_raises_system_exit(self) -> None:
        with pytest.raises(SystemExit) as exc_info:
            parse_args(["--version"])
        assert exc_info.value.code == 0
