"""Argument parser for the BigFix-RoleSync CLI.

Defines four subcommands:
  run           — execute the full sync pipeline
  validate      — check all infrastructure (config, DB, CSV, API)
  reset-db      — clear results and audit_log tables
  export-audit  — export audit_log to CSV
"""

import argparse
import sys
from typing import Callable


def _placeholder_handler(name: str) -> Callable:
    """Return a placeholder handler that prints a message and exits."""

    def handler(args: argparse.Namespace) -> int:  # noqa: ARG001
        print(f"[{name}] subcommand not yet implemented.")
        return 0

    handler.__name__ = f"handle_{name.replace('-', '_')}"
    return handler


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments and return a Namespace.

    Each subcommand is mapped to a ``func`` attribute on the returned
    Namespace so the main entry-point can call ``args.func(args)``.
    """
    parser = argparse.ArgumentParser(
        prog="bigfix-rolesync",
        description=(
            "BigFix-RoleSync: automated IAM orchestrator for the BigFix Root Server.\n"
            "Ingests user/role data, detects changes, and dispatches BigFix tasks."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 1.0.0",
    )
    parser.add_argument(
        "--config",
        metavar="PATH",
        default=None,
        help="Path to config.json (default: config/config.json relative to project root)",
    )

    subparsers = parser.add_subparsers(
        title="subcommands",
        dest="command",
        metavar="COMMAND",
    )
    subparsers.required = True

    # ------------------------------------------------------------------ #
    # run
    # ------------------------------------------------------------------ #
    run_parser = subparsers.add_parser(
        "run",
        help="Execute the full sync pipeline (ingest, match, dispatch)",
        description=(
            "Run the complete BigFix-RoleSync pipeline:\n"
            "  1. Ingest BigFix inventory and Axonious CSV\n"
            "  2. Evaluate role eligibility rules\n"
            "  3. Detect changes since last run\n"
            "  4. Dispatch BigFix tasks for changed users (unless --dry-run)\n"
            "  5. Write audit log entries"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help=(
            "Evaluate rules and write DB results but do NOT dispatch BigFix tasks. "
            "Audit log entries are written with status=DRY_RUN."
        ),
    )
    run_parser.add_argument(
        "--config",
        metavar="PATH",
        default=None,
        dest="run_config",
        help="Path to config.json (overrides global --config)",
    )
    run_parser.set_defaults(func=_placeholder_handler("run"))

    # ------------------------------------------------------------------ #
    # validate
    # ------------------------------------------------------------------ #
    validate_parser = subparsers.add_parser(
        "validate",
        help="Check all infrastructure: config, DB, CSV path, BigFix API",
        description=(
            "Validates the current environment:\n"
            "  • Config file exists and all required fields are present\n"
            "  • DB file is writable (or creatable)\n"
            "  • Axonious CSV path exists\n"
            "  • BigFix API is reachable\n\n"
            "Exits 0 on success, 1 on any failure."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    validate_parser.set_defaults(func=_placeholder_handler("validate"))

    # ------------------------------------------------------------------ #
    # reset-db
    # ------------------------------------------------------------------ #
    reset_parser = subparsers.add_parser(
        "reset-db",
        help="Clear the results and audit_log tables (destructive)",
        description=(
            "Deletes all rows from the 'results' and 'audit_log' tables.\n"
            "Role definitions are NOT affected.\n\n"
            "You will be prompted for confirmation unless --force is supplied.\n"
            "Exits 0 on success, 1 on cancel or error."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    reset_parser.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Skip the confirmation prompt.",
    )
    reset_parser.set_defaults(func=_placeholder_handler("reset-db"))

    # ------------------------------------------------------------------ #
    # export-audit
    # ------------------------------------------------------------------ #
    export_parser = subparsers.add_parser(
        "export-audit",
        help="Export the audit_log table to CSV",
        description=(
            "Reads the audit_log table and writes CSV to stdout or a file.\n\n"
            "Columns: timestamp, user_name, computer_id, old_role, new_role, task_id, status"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    export_parser.add_argument(
        "--since",
        metavar="YYYY-MM-DD",
        default=None,
        help="Only include audit entries on or after this date.",
    )
    export_parser.add_argument(
        "--role",
        metavar="ROLE_NAME",
        default=None,
        help="Filter by assigned role name (new_role column).",
    )
    export_parser.add_argument(
        "--output",
        metavar="FILE",
        default=None,
        help="Write CSV to FILE instead of stdout.",
    )
    export_parser.set_defaults(func=_placeholder_handler("export-audit"))

    return parser.parse_args(argv)
