"""End-to-end integration tests for the full ingest pipeline (Phase 2, FUN-01).

Tests in this module exercise the complete path:
  BigFixClient.fetch() → AxoniousParser.parse() → StagingManager.load_*()
  → IdentityMatcher.match() → D-20 ingestion_complete log event.

All HTTP calls are mocked; the DuckDB connection is a real in-memory instance.
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Skip entire module if the ingest package does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest")

from bigfix_rolesync.__main__ import handle_run
from bigfix_rolesync.ingest import (
    AxoniousParser,
    BigFixClient,
    IdentityMatcher,
    StagingManager,
)
from bigfix_rolesync.logging.setup import LoggerFactory


@pytest.fixture(autouse=True)
def reset_logger_factory():
    """Reset LoggerFactory._configured between tests to preserve test isolation.

    handle_run() calls LoggerFactory.configure() which sets the class-level
    _configured flag.  If not reset, subsequent tests that instantiate a new
    LoggerFactory will see _configured=True and skip creating log dirs/handlers,
    causing test_logging_setup.py to fail when run after this module.
    """
    yield
    LoggerFactory._configured = False
    # Remove any handlers added to the bigfix_rolesync root logger
    bf_logger = logging.getLogger("bigfix_rolesync")
    for handler in list(bf_logger.handlers):
        handler.close()
        bf_logger.removeHandler(handler)


# ---------------------------------------------------------------------------
# Shared test data
# ---------------------------------------------------------------------------

# BESAPI XML from conftest.SAMPLE_BESAPI_XML:
#   computer_id 11111 → "jsmith|bjones" (two users)
#   computer_id 22222 → "Wagga" (placeholder — D-05)
SAMPLE_BESAPI_XML = """\
<BESAPI xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" \
xsi:noNamespaceSchemaLocation="BESAPI.xsd">
  <Query Resource="(((id of item 0 of it), ...) of ...)">
    <Result>
      <Tuple>
        <Answer type="integer">11111</Answer>
        <Answer type="string">jsmith|bjones</Answer>
      </Tuple>
      <Tuple>
        <Answer type="integer">22222</Answer>
        <Answer type="string">Wagga</Answer>
      </Tuple>
    </Result>
    <Evaluation>
      <Time>3.1ms</Time>
      <Plurality>Plural</Plurality>
    </Evaluation>
  </Query>
</BESAPI>"""

# Axonious CSV: jsmith is matched by userId; bjones is not in Axonious (→ stg_unmatched)
AXONIOUS_CSV_CONTENT = (
    "email,firstName,lastName,title,department,adGroups,userId,entraid\n"
    "jsmith@example.com,John,Smith,Engineer,IT,GroupA|GroupB,jsmith,jsmith@corp.onmicrosoft.com\n"
)

TODAY = datetime.date.today()

# BigFixClient.fetch() return value that matches SAMPLE_BESAPI_XML
BF_RECORDS = [
    {"computer_id": "11111", "computer_name": None, "user_name": "jsmith", "snapshot_date": TODAY},
    {"computer_id": "11111", "computer_name": None, "user_name": "bjones", "snapshot_date": TODAY},
    # Wagga is filtered by BigFixClient._parse_besapi — not in bf_records
]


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
# TestIngestPipeline — direct pipeline without handle_run()
# ---------------------------------------------------------------------------

class TestIngestPipeline:
    """End-to-end integration tests for the full ingestion pipeline (FUN-01)."""

    def test_end_to_end_wagga_filtered(self, staging_conn, tmp_path: Path) -> None:
        """After a full pipeline run no row with user_name='Wagga' exists in
        stg_bigfix_computers (D-05 filter enforced by BigFixClient).

        Also verifies:
          - jsmith is matched (not in stg_unmatched)
          - bjones is unmatched (in stg_unmatched, not in Axonious CSV)
        """
        # Write temp Axonious CSV with one row (jsmith only)
        ax_csv = tmp_path / "axonious.csv"
        ax_csv.write_text(AXONIOUS_CSV_CONTENT, encoding="utf-8")

        # Build a mocked BigFixClient.fetch() backed by SAMPLE_BESAPI_XML.
        # We call the internal _parse_besapi to get the already-filtered list;
        # Wagga is filtered inside BigFixClient itself (D-05).
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = SAMPLE_BESAPI_XML
        mock_response.raise_for_status = MagicMock()

        mock_session = MagicMock()
        mock_session.post.return_value = mock_response

        # Set up staging tables on the shared connection
        staging = StagingManager(staging_conn)
        staging.create_tables()

        # Patch requests.Session so BigFixClient uses our mock
        with patch("bigfix_rolesync.ingest.bigfix_client.requests.Session",
                   return_value=mock_session):
            client = BigFixClient(
                base_url="https://bigfix.example.com:52311/api",
                username="svc_account",
                api_token="token",
                ssl_verify=True,
                timeout=10,
            )
            bf_records = client.fetch()

        # Load into staging
        staging.load_bigfix_computers(bf_records)

        # Parse Axonious CSV and load
        ax_rows = AxoniousParser().parse(str(ax_csv))
        staging.load_axonious_users(ax_rows)

        # Run identity matching on the shared connection
        IdentityMatcher().match(staging_conn, bf_records, ax_rows)

        # D-05: Wagga must not appear in stg_bigfix_computers
        wagga_count = staging_conn.execute(
            "SELECT COUNT(*) FROM stg_bigfix_computers WHERE user_name = 'Wagga'"
        ).fetchone()[0]
        assert wagga_count == 0, "Wagga placeholder must be filtered before loading"

        # jsmith should NOT be in stg_unmatched (matched via userId strategy)
        jsmith_unmatched = staging_conn.execute(
            "SELECT COUNT(*) FROM stg_unmatched WHERE bigfix_username = 'jsmith'"
        ).fetchone()[0]
        assert jsmith_unmatched == 0, "jsmith should be matched (userId strategy)"

        # bjones should be in stg_unmatched (not in Axonious CSV)
        bjones_unmatched = staging_conn.execute(
            "SELECT COUNT(*) FROM stg_unmatched WHERE bigfix_username = 'bjones'"
        ).fetchone()[0]
        assert bjones_unmatched == 1, "bjones should be unmatched (not in Axonious)"


# ---------------------------------------------------------------------------
# TestHandleRunIntegration — full handle_run() invocation
# ---------------------------------------------------------------------------

class TestHandleRunIntegration:
    """Integration tests for handle_run() orchestrating the full pipeline."""

    def _make_config(self, tmp_path: Path) -> Path:
        """Write a temp config.json and Axonious CSV; return config path."""
        ax_csv = tmp_path / "axonious.csv"
        ax_csv.write_text(AXONIOUS_CSV_CONTENT, encoding="utf-8")

        db_path = tmp_path / "rolesync.db"
        from bigfix_rolesync.db.schema import initialize_db
        initialize_db(str(db_path))

        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        cfg = {
            "bigfix_api_url": "https://bigfix.example.com:52311/api",
            "bigfix_api_token": "supersecrettoken",
            "bigfix_api_username": "svc_bigfix_rolesync",
            "bigfix_timeout_sec": 30,
            "db_path": str(db_path),
            "log_level": "INFO",
            "log_dir": str(log_dir),
            "dry_run": False,
            "axonious_csv_path": str(ax_csv),
            "ssl_verify": True,
        }
        cfg_path = tmp_path / "config.json"
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        return cfg_path

    def test_handle_run_pipeline(self, tmp_path: Path) -> None:
        """handle_run() runs full ingest pipeline and returns exit code 0."""
        cfg_path = self._make_config(tmp_path)
        args = _make_args(dry_run=False)

        with patch(
            "bigfix_rolesync.ingest.bigfix_client.BigFixClient.fetch",
            return_value=BF_RECORDS,
        ):
            result = handle_run(args, config_path=cfg_path)

        assert result == 0, f"handle_run() returned {result}, expected 0"

    def test_ingestion_complete_log_event(
        self, tmp_path: Path
    ) -> None:
        """After pipeline completion, exactly one INFO ingestion_complete event
        exists with all six D-20 keys: event, bigfix_rows, axonious_rows,
        matched, unmatched, elapsed_sec.

        The event must be at INFO level (not WARNING — D-20).

        Strategy: LoggerFactory.configure() sets propagate=False on the
        'bigfix_rolesync' logger, so pytest's caplog handler never receives
        records.  We add a custom in-memory handler directly to the
        'bigfix_rolesync' logger AFTER configure() runs, capturing records
        that are emitted to that logger's handler list.
        """
        cfg_path = self._make_config(tmp_path)
        args = _make_args(dry_run=False)

        # Custom handler that collects LogRecord objects in a list
        class _ListHandler(logging.Handler):
            def __init__(self):
                super().__init__(level=logging.DEBUG)
                self.records: list[logging.LogRecord] = []

            def emit(self, record: logging.LogRecord) -> None:
                self.records.append(record)

        capture_handler = _ListHandler()
        bf_logger = logging.getLogger("bigfix_rolesync")

        # Patch LoggerFactory.configure so we can inject our handler right after
        # the production configure() sets up the file handlers and propagate=False.
        original_configure = LoggerFactory.configure

        def patched_configure(self_inner):  # noqa: ANN001
            original_configure(self_inner)
            # Inject our capture handler after file handlers are attached
            bf_logger.addHandler(capture_handler)

        with patch.object(LoggerFactory, "configure", patched_configure):
            with patch(
                "bigfix_rolesync.ingest.bigfix_client.BigFixClient.fetch",
                return_value=BF_RECORDS,
            ):
                result = handle_run(args, config_path=cfg_path)

        assert result == 0, f"handle_run() returned {result}, expected 0"

        # Find records whose ctx has event == 'ingestion_complete'
        complete_records = [
            rec
            for rec in capture_handler.records
            if getattr(rec, "ctx", {}).get("event") == "ingestion_complete"
        ]

        assert len(complete_records) == 1, (
            f"Expected exactly 1 ingestion_complete log record, "
            f"found {len(complete_records)}"
        )

        rec = complete_records[0]

        # D-20: must be INFO level (not WARNING)
        assert rec.levelno == logging.INFO, (
            f"ingestion_complete must be INFO level, got {rec.levelname}"
        )

        # D-20: all six required keys must be present in ctx
        ctx = rec.ctx
        required_keys = {"event", "bigfix_rows", "axonious_rows", "matched", "unmatched", "elapsed_sec"}
        missing_keys = required_keys - set(ctx.keys())
        assert not missing_keys, (
            f"ingestion_complete ctx missing keys: {missing_keys}"
        )

        # Sanity-check values
        assert ctx["event"] == "ingestion_complete"
        assert isinstance(ctx["bigfix_rows"], int)
        assert isinstance(ctx["axonious_rows"], int)
        assert isinstance(ctx["matched"], int)
        assert isinstance(ctx["unmatched"], int)
        assert isinstance(ctx["elapsed_sec"], float)
