"""Wave 0 stubs for end-to-end ingest pipeline — all tests skipped until Wave 4 implements."""

from __future__ import annotations

import pytest

# Skip entire module if the ingest package does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest")


class TestIngestPipeline:
    """End-to-end integration tests for the full ingestion pipeline (FUN-01)."""

    @pytest.mark.skip(reason="Wave 4 implements")
    def test_handle_run_pipeline(self) -> None:
        """handle_run() invokes the full ingestion pipeline (BigFixClient.fetch →
        AxoniousParser.parse → StagingManager.load_* → IdentityMatcher.match) and
        returns exit code 0 on success."""
        pass

    @pytest.mark.skip(reason="Wave 4 implements")
    def test_end_to_end_wagga_filtered(self, staging_conn, sample_besapi_xml) -> None:
        """End-to-end: after a full pipeline run using sample_besapi_xml, no row with
        user_name='Wagga' exists in stg_bigfix_computers (D-05 filter enforced)."""
        pass

    @pytest.mark.skip(reason="Wave 4 implements")
    def test_ingestion_complete_log_event(self, staging_conn, tmp_path) -> None:
        """After pipeline completion, exactly one JSON INFO log entry exists in
        execution.log with keys: event='ingestion_complete', bigfix_rows, axonious_rows,
        matched, unmatched, elapsed_sec (D-20 structured log event)."""
        pass
