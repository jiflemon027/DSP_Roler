"""Entry point for BigFix-RoleSync: ``python -m bigfix_rolesync``.

Wires the argparse CLI to four subcommand handlers:
  run           — execute the full sync pipeline
  validate      — check all infrastructure
  reset-db      — clear results and audit_log tables
  export-audit  — export audit_log to CSV

Exit codes:
  0  success
  1  runtime / validation error
  2  configuration error
"""

from __future__ import annotations

import sys
from pathlib import Path

from bigfix_rolesync.cli.parser import parse_args


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and dispatch to the appropriate handler.

    Args:
        argv: Override sys.argv (useful in tests).

    Returns:
        Integer exit code (0 = success, 1 = error, 2 = config error).
    """
    args = parse_args(argv)

    # Resolve config path: prefer subcommand-level flag, then global flag
    config_path: Path | None = None
    run_cfg = getattr(args, "run_config", None)
    global_cfg = getattr(args, "config", None)
    if run_cfg:
        config_path = Path(run_cfg)
    elif global_cfg:
        config_path = Path(global_cfg)

    return args.func(args, config_path=config_path)


if __name__ == "__main__":
    sys.exit(main())


# ---------------------------------------------------------------------------
# Subcommand handlers
# ---------------------------------------------------------------------------

def handle_run(args, config_path: Path | None = None) -> int:  # type: ignore[no-untyped-def]
    """Handler for ``bigfix-rolesync run``.

    Logs start/end with timestamps.  Full pipeline wiring happens in Phase 2+.
    """
    import datetime

    from bigfix_rolesync.config.loader import ConfigLoader, ConfigError
    from bigfix_rolesync.logging.setup import LoggerFactory
    from bigfix_rolesync.db.schema import initialize_db

    # ------------------------------------------------------------------
    # Load config
    # ------------------------------------------------------------------
    try:
        loader = ConfigLoader()
        config = loader.load(config_path)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    # ------------------------------------------------------------------
    # Set up logging
    # ------------------------------------------------------------------
    log_dir = config.get("log_dir", "logs")
    log_level = config.get("log_level", "INFO")
    factory = LoggerFactory(log_dir=log_dir, level=log_level)
    factory.configure()
    logger = LoggerFactory.get_logger("main")

    dry_run = getattr(args, "dry_run", False) or config.get("dry_run", False)

    start_ts = datetime.datetime.now(datetime.timezone.utc).isoformat()
    logger.info(
        "Pipeline starting",
        extra={"ctx": {"dry_run": dry_run, "started_at": start_ts}},
    )
    print(f"Pipeline starting... (dry_run={dry_run})")

    # ------------------------------------------------------------------
    # Ensure DB schema
    # ------------------------------------------------------------------
    try:
        db_path = config.get("db_path", "data/rolesync.db")
        initialize_db(db_path)
        logger.info("Database initialised", extra={"ctx": {"db_path": db_path}})
    except Exception as exc:  # noqa: BLE001
        logger.error("Database initialisation failed", extra={"ctx": {"error": str(exc)}})
        print(f"Database error: {exc}", file=sys.stderr)
        return 1

    # Full pipeline (ingest → match → detect → dispatch) is implemented in Phases 2-4.
    print("Pipeline complete (scaffold only — full pipeline wired in Phase 2+).")

    end_ts = datetime.datetime.now(datetime.timezone.utc).isoformat()
    logger.info(
        "Pipeline complete",
        extra={"ctx": {"dry_run": dry_run, "ended_at": end_ts}},
    )
    return 0


def handle_validate(args, config_path: Path | None = None) -> int:  # type: ignore[no-untyped-def]
    """Handler for ``bigfix-rolesync validate``."""
    from bigfix_rolesync.validators.config_validator import ConfigValidator

    validator = ConfigValidator(config_path=config_path)
    results = validator.run_all_checks()

    all_passed = True
    for check_name, success, message in results:
        status = "PASS" if success else "FAIL"
        print(f"  [{status}] {check_name}: {message}")
        if not success:
            all_passed = False

    if all_passed:
        print("\nAll checks passed.")
        return 0
    else:
        print("\nOne or more checks failed.", file=sys.stderr)
        return 1


def handle_reset_db(args, config_path: Path | None = None) -> int:  # type: ignore[no-untyped-def]
    """Handler for ``bigfix-rolesync reset-db``.

    Prompts for confirmation unless --force is supplied.
    Clears results and audit_log tables.
    """
    from bigfix_rolesync.config.loader import ConfigLoader, ConfigError
    from bigfix_rolesync.db.connection import open_connection

    try:
        loader = ConfigLoader()
        config = loader.load(config_path)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    force = getattr(args, "force", False)
    if not force:
        answer = input(
            "Are you sure? This will delete all results and audit records. "
            "Type 'yes' to confirm: "
        )
        if answer.strip().lower() != "yes":
            print("Reset cancelled.")
            return 1

    db_path = config.get("db_path", "data/rolesync.db")

    try:
        with open_connection(db_path) as conn:
            results_count = conn.execute("SELECT COUNT(*) FROM results").fetchone()[0]
            audit_count = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
            conn.execute("DELETE FROM results")
            conn.execute("DELETE FROM audit_log")
            conn.commit()

        print(
            f"Reset complete. Deleted {results_count} result row(s) "
            f"and {audit_count} audit_log row(s)."
        )
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"Reset failed: {exc}", file=sys.stderr)
        return 1


def handle_export_audit(args, config_path: Path | None = None) -> int:  # type: ignore[no-untyped-def]
    """Handler for ``bigfix-rolesync export-audit``.

    Exports audit_log to CSV (stdout or --output file).
    Supports --since YYYY-MM-DD and --role ROLE_NAME filters.
    """
    import csv
    import io

    from bigfix_rolesync.config.loader import ConfigLoader, ConfigError
    from bigfix_rolesync.db.connection import open_connection

    try:
        loader = ConfigLoader()
        config = loader.load(config_path)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    db_path = config.get("db_path", "data/rolesync.db")
    since = getattr(args, "since", None)
    role = getattr(args, "role", None)
    output_file = getattr(args, "output", None)

    query = (
        "SELECT timestamp, user_name, computer_id, old_role, new_role, task_id, status "
        "FROM audit_log WHERE 1=1"
    )
    params: list[str] = []

    if since:
        query += " AND timestamp >= ?"
        params.append(since)
    if role:
        query += " AND new_role = ?"
        params.append(role)
    query += " ORDER BY timestamp ASC"

    try:
        with open_connection(db_path) as conn:
            rows = conn.execute(query, params).fetchall()

        fieldnames = ["timestamp", "user_name", "computer_id", "old_role", "new_role", "task_id", "status"]

        if output_file:
            with open(output_file, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                writer.writeheader()
                for row in rows:
                    writer.writerow(dict(row))
            print(f"Exported {len(rows)} row(s) to {output_file}.")
        else:
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow(dict(row))
            sys.stdout.write(buf.getvalue())

        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"Export failed: {exc}", file=sys.stderr)
        return 1
