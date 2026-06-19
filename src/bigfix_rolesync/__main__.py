"""Entry point for BigFix-RoleSync: ``python -m bigfix_rolesync``.

Wires the argparse CLI to four subcommand handlers:
  run           -- execute the full sync pipeline
  validate      -- check all infrastructure
  reset-db      -- clear results and audit_log tables
  export-audit  -- export audit_log to CSV

Exit codes:
  0  success
  1  runtime / validation error
  2  configuration error
"""

from __future__ import annotations

import csv
import datetime
import io
import sys
import time
from pathlib import Path

import duckdb

from bigfix_rolesync.config.loader import ConfigLoader, ConfigError
from bigfix_rolesync.db.connection import open_connection
from bigfix_rolesync.db.schema import initialize_db
from bigfix_rolesync.ingest import (
    AxoniousParser,
    BigFixClient,
    IdentityMatcher,
    StagingManager,
)
from bigfix_rolesync.logging.setup import LoggerFactory
from bigfix_rolesync.validators.config_validator import ConfigValidator


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and dispatch to the appropriate handler.

    Args:
        argv: Override sys.argv (useful in tests).

    Returns:
        Integer exit code (0 = success, 1 = error, 2 = config error).
    """
    # Import parser here to avoid circular import at module load time
    from bigfix_rolesync.cli.parser import parse_args  # noqa: PLC0415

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

    # ------------------------------------------------------------------
    # Phase 2 ingestion pipeline (D-16: single DuckDB connection)
    # ------------------------------------------------------------------
    start_perf = time.perf_counter()

    # D-16: ONE in-memory DuckDB connection for the entire pipeline.
    # All components receive this connection — never create their own.
    staging_conn = duckdb.connect(":memory:")
    try:
        # 1. Create DuckDB staging tables (stg_bigfix_computers,
        #    stg_axonious_users, stg_unmatched) + indexes (D-15).
        staging = StagingManager(staging_conn)
        try:
            staging.create_tables()
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "Staging table creation failed",
                extra={"ctx": {"error": str(exc)}},
            )
            print(f"Staging error: {exc}", file=sys.stderr)
            return 1

        # 2. BigFix API fetch → load into stg_bigfix_computers (FUN-01.1/01.2)
        try:
            client = BigFixClient(
                base_url=config["bigfix_api_url"],
                username=config["bigfix_api_username"],
                api_token=config["bigfix_api_token"],  # never logged (NFR-03)
                ssl_verify=config.get("ssl_verify", True),
                timeout=config.get("bigfix_timeout_sec", 30),
            )
            bf_records = client.fetch()
            staging.load_bigfix_computers(bf_records)
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "BigFix fetch failed",
                extra={"ctx": {"error": str(exc)}},
            )
            print(f"BigFix fetch error: {exc}", file=sys.stderr)
            return 1

        # 3. Axonious CSV parse → load into stg_axonious_users (FUN-01.3/01.4)
        try:
            parser = AxoniousParser()
            ax_rows = parser.parse(config["axonious_csv_path"])
            staging.load_axonious_users(ax_rows)
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "Axonious parse failed",
                extra={"ctx": {"error": str(exc)}},
            )
            print(f"Axonious parse error: {exc}", file=sys.stderr)
            return 1

        # 4. Identity matching → unmatched rows to stg_unmatched (FUN-01.5)
        try:
            IdentityMatcher().match(staging_conn, bf_records, ax_rows)
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "Identity matching failed",
                extra={"ctx": {"error": str(exc)}},
            )
            print(f"Identity match error: {exc}", file=sys.stderr)
            return 1

        # 5. Compute counts for D-20 structured log event
        bigfix_rows = len(bf_records)
        axonious_rows = len(ax_rows)
        unmatched = staging_conn.execute(
            "SELECT COUNT(*) FROM stg_unmatched"
        ).fetchone()[0]
        matched = bigfix_rows - unmatched
        elapsed_sec = round(time.perf_counter() - start_perf, 1)

        # D-20: single structured INFO ingestion_complete event (not WARNING)
        # Note: dry_run does not skip ingestion — reads only, no external mutation.
        # Dispatch gating for dry_run is Phase 4's responsibility.
        logger.info(
            "ingestion_complete",
            extra={
                "ctx": {
                    "event": "ingestion_complete",
                    "bigfix_rows": bigfix_rows,
                    "axonious_rows": axonious_rows,
                    "matched": matched,
                    "unmatched": unmatched,
                    "elapsed_sec": elapsed_sec,
                }
            },
        )

    finally:
        staging_conn.close()

    end_ts = datetime.datetime.now(datetime.timezone.utc).isoformat()
    logger.info(
        "Pipeline complete",
        extra={"ctx": {"dry_run": dry_run, "ended_at": end_ts}},
    )
    return 0


def handle_validate(args, config_path: Path | None = None) -> int:  # type: ignore[no-untyped-def]
    """Handler for ``bigfix-rolesync validate``."""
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

        fieldnames = [
            "timestamp", "user_name", "computer_id",
            "old_role", "new_role", "task_id", "status",
        ]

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
