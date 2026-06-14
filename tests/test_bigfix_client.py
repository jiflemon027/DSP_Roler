"""Wave 0 stubs for bigfix_client.py — all tests skipped until Wave 3 implements."""

from __future__ import annotations

import pytest

# Skip entire module if the production module does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest.bigfix_client")

from bigfix_rolesync.ingest import BigFixClient  # noqa: E402


class TestBigFixClientAuth:
    """Tests for HTTP Basic Auth header construction (FUN-01.1, NFR-03.1)."""

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_auth_header(self) -> None:
        """BigFixClient sends HTTP Basic Auth credentials on every POST to /api/query."""
        pass

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_token_not_logged(self) -> None:
        """The API token (password) is never written to any log output (NFR-03.1)."""
        pass


class TestBigFixClientFetch:
    """Tests for BESAPI XML parsing and Wagga filtering (FUN-01.2)."""

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_fetch_parses_tuples(self) -> None:
        """fetch() parses BESAPI XML Tuple elements into a list of dicts with
        computer_id and user_name fields."""
        pass

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_wagga_filtered(self) -> None:
        """Records where user_name is 'Wagga' are filtered out before fetch() returns
        (D-05: Wagga is the BigFix no-user placeholder)."""
        pass


class TestBigFixClientRetry:
    """Tests for exponential backoff retry logic (NFR-02.2)."""

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_retry_on_503(self) -> None:
        """fetch() retries up to max_attempts times when the server returns 503."""
        pass

    @pytest.mark.skip(reason="Wave 3 implements")
    def test_max_retries_raises(self) -> None:
        """fetch() raises an exception after exhausting all retry attempts (NFR-02.2)."""
        pass
