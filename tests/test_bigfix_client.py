"""Tests for bigfix_client.py — BigFix REST API client (FUN-01.1, FUN-01.2, NFR-02.2, NFR-03.1)."""

from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

import pytest
import requests

# Skip entire module if the production module does not exist yet (Wave 1 safe).
pytest.importorskip("bigfix_rolesync.ingest.bigfix_client")

from bigfix_rolesync.ingest import BigFixClient  # noqa: E402
from tests.conftest import SAMPLE_BESAPI_XML  # noqa: E402

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_BASE_URL = "https://bigfix.example.com:52311/api"
_USERNAME = "svc_bigfix_rolesync"
_TOKEN = "supersecrettoken"


def _make_client(**kwargs) -> BigFixClient:
    """Return a BigFixClient with test credentials."""
    return BigFixClient(_BASE_URL, _USERNAME, _TOKEN, **kwargs)


def _ok_response(xml: str = SAMPLE_BESAPI_XML) -> MagicMock:
    """Return a mock requests.Response with status 200 and xml body."""
    resp = MagicMock()
    resp.status_code = 200
    resp.text = xml
    resp.raise_for_status.return_value = None
    return resp


def _error_response(status_code: int) -> MagicMock:
    """Return a mock requests.Response whose raise_for_status raises HTTPError."""
    resp = MagicMock()
    resp.status_code = status_code
    http_err = requests.HTTPError(f"{status_code} Error")
    http_err.response = resp
    resp.raise_for_status.side_effect = http_err
    return resp


# ---------------------------------------------------------------------------
# TestBigFixClientAuth — FUN-01.1, NFR-03.1
# ---------------------------------------------------------------------------


class TestBigFixClientAuth:
    """Tests for HTTP Basic Auth header construction (FUN-01.1, NFR-03.1)."""

    def test_auth_header(self) -> None:
        """BigFixClient sets session.auth to (username, token) for Basic Auth (D-02).

        Verifies: MockSession.return_value.auth == ("svc_bigfix_rolesync", "supersecrettoken")
        """
        with patch("bigfix_rolesync.ingest.bigfix_client.requests.Session") as MockSession:
            _make_client()
            # session.auth must be the (username, api_token) tuple for HTTP Basic Auth
            assert MockSession.return_value.auth == (_USERNAME, _TOKEN)

    def test_token_not_logged(self, caplog: pytest.LogCaptureFixture) -> None:
        """The API token is never present in any log record during fetch() (NFR-03.1).

        Patches requests.Session, runs a full fetch(), then asserts the token
        string does not appear in any log message or args.
        """
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.requests.Session"
        ) as MockSession:
            instance = MockSession.return_value
            instance.post.return_value = _ok_response()

            with caplog.at_level(logging.DEBUG, logger="bigfix_rolesync"):
                client = _make_client()
                client.fetch()

        for record in caplog.records:
            assert _TOKEN not in record.getMessage(), (
                f"Token found in log message: {record.getMessage()!r}"
            )
            assert _TOKEN not in str(record.args), (
                f"Token found in log args: {record.args!r}"
            )
            ctx = getattr(record, "ctx", None)
            if ctx is not None:
                assert _TOKEN not in str(ctx), (
                    f"Token found in log ctx: {ctx!r}"
                )


# ---------------------------------------------------------------------------
# TestBigFixClientFetch — FUN-01.2
# ---------------------------------------------------------------------------


class TestBigFixClientFetch:
    """Tests for BESAPI XML parsing and Wagga filtering (FUN-01.2)."""

    def test_fetch_parses_tuples(self) -> None:
        """fetch() with SAMPLE_BESAPI_XML returns 2 records: jsmith and bjones.

        SAMPLE_BESAPI_XML has computer 11111 with pipe-separated 'jsmith|bjones'
        and computer 22222 with 'Wagga'.  fetch() must return exactly 2 dicts
        with user_name keys and no Wagga record.
        """
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.requests.Session"
        ) as MockSession:
            instance = MockSession.return_value
            instance.post.return_value = _ok_response()

            client = _make_client()
            records = client.fetch()

        assert len(records) == 2  # noqa: PLR2004
        assert all("user_name" in r for r in records)
        assert all("computer_id" in r for r in records)
        assert all("snapshot_date" in r for r in records)
        user_names = {r["user_name"] for r in records}
        assert user_names == {"jsmith", "bjones"}

    def test_wagga_filtered(self) -> None:
        """Records where user_name is 'Wagga' are filtered out (D-05).

        SAMPLE_BESAPI_XML includes computer 22222 with 'Wagga' — that tuple
        must not appear in the returned records at all.
        """
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.requests.Session"
        ) as MockSession:
            instance = MockSession.return_value
            instance.post.return_value = _ok_response()

            client = _make_client()
            records = client.fetch()

        assert all(r["user_name"] != "Wagga" for r in records)
        # The Wagga computer_id must also be absent
        assert all(r["computer_id"] != "22222" for r in records)


# ---------------------------------------------------------------------------
# TestBigFixClientRetry — NFR-02.2, D-08
# ---------------------------------------------------------------------------


class TestBigFixClientRetry:
    """Tests for exponential backoff retry logic (NFR-02.2, D-08)."""

    def test_retry_on_503(self) -> None:
        """fetch() retries on HTTP 503 and succeeds on the 3rd attempt (D-08).

        post.side_effect = [503-raising, 503-raising, 200-ok].
        After fetch() returns successfully, post must have been called 3 times.
        """
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.requests.Session"
        ) as MockSession, patch(
            "bigfix_rolesync.ingest.bigfix_client.time.sleep"
        ):
            instance = MockSession.return_value
            instance.post.side_effect = [
                _error_response(503),
                _error_response(503),
                _ok_response(),
            ]

            client = _make_client()
            records = client.fetch()

        assert instance.post.call_count == 3  # noqa: PLR2004
        assert len(records) == 2  # noqa: PLR2004

    def test_max_retries_raises(self) -> None:
        """fetch() raises requests.Timeout after exhausting all 3 attempts (NFR-02.2).

        post always raises Timeout.  After 3 attempts fetch() must re-raise.
        """
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.requests.Session"
        ) as MockSession, patch(
            "bigfix_rolesync.ingest.bigfix_client.time.sleep"
        ):
            instance = MockSession.return_value
            instance.post.side_effect = requests.Timeout("Connection timed out")

            client = _make_client()
            with pytest.raises(requests.Timeout):
                client.fetch()

        assert instance.post.call_count == 3  # noqa: PLR2004

    def test_4xx_not_retried(self) -> None:
        """fetch() raises immediately on 400 Bad Request — no retry (Pitfall 7, D-08).

        A 4xx error will never self-resolve; retrying wastes time and masks the
        real error (e.g. bad relevance expression or wrong credentials).
        """
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.requests.Session"
        ) as MockSession, patch(
            "bigfix_rolesync.ingest.bigfix_client.time.sleep"
        ):
            instance = MockSession.return_value
            instance.post.side_effect = [_error_response(400)]

            client = _make_client()
            with pytest.raises(requests.HTTPError):
                client.fetch()

        # Only 1 attempt — 4xx must not be retried
        assert instance.post.call_count == 1


# ---------------------------------------------------------------------------
# TestBigFixClientSecurity — T-02-03a, T-02-03b
# ---------------------------------------------------------------------------


class TestBigFixClientSecurity:
    """Tests for security properties (T-02-03a credential logging, T-02-03b SSL)."""

    def test_ssl_verify_true_by_default(self) -> None:
        """session.verify is True by default (D-06, T-02-03b)."""
        with patch(
            "bigfix_rolesync.ingest.bigfix_client.requests.Session"
        ) as MockSession:
            _make_client()
            assert MockSession.return_value.verify is True

    def test_ssl_verify_false_logs_warning(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """ssl_verify=False emits a WARNING at construction time (D-06, T-02-03b)."""
        with patch("bigfix_rolesync.ingest.bigfix_client.requests.Session"), patch(
            "bigfix_rolesync.ingest.bigfix_client.urllib3"
        ):
            with caplog.at_level(logging.WARNING, logger="bigfix_rolesync"):
                _make_client(ssl_verify=False)

        warning_messages = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
        assert any("SSL verification disabled" in m for m in warning_messages), (
            f"Expected SSL warning not found. Records: {warning_messages}"
        )
