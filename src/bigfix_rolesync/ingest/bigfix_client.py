"""BigFix REST API client for BigFix-RoleSync.

Authenticates via HTTP Basic Auth (username + API token) on a
``requests.Session`` — no ``/api/login`` step required (D-02).

A single POST to ``/api/query`` with the verbatim D-04 relevance expression
returns all logged-on computer/user pairs as BESAPI XML (D-01, D-03).

The client filters the ``"Wagga"`` placeholder (D-05), configures SSL
verification from the caller (D-06), and retries transient failures with
exponential backoff (D-08).  The API token is NEVER written to any log output
(NFR-03.1, T-02-03a).

Design decisions (from CONTEXT.md):
  D-01  Response format is BESAPI XML — parse with xml.etree.ElementTree
  D-02  Auth is HTTP Basic Auth — requests.Session(auth=(username, api_token))
  D-03  Query endpoint is /api/query — single POST, all computers + users
  D-04  Relevance expression is provided verbatim — do not modify
  D-05  "Wagga" placeholder means no users logged on — filter before processing
  D-06  SSL verification is configurable — ssl_verify: true by default
  D-08  Manual retry loop with exponential backoff 1s/2s/4s, 3 attempts max
"""

from __future__ import annotations

import datetime
import time
import xml.etree.ElementTree as ET

import requests
import urllib3

from bigfix_rolesync.logging.setup import LoggerFactory


# ---------------------------------------------------------------------------
# D-04 relevance expression — VERBATIM, do not modify or reformat
# ---------------------------------------------------------------------------

RELEVANCE_EXPR: str = (
    "((  item 0 of it as string , item 1 of it    ) of  (((id of item 0 of it),"
    "  (if (exists result (item 0 of it, item 1 of it) and  exists values of result"
    " (item 0 of it, item 1 of it) ) then concatenation \"|\" of ( values of result"
    " (item 0 of it, item 1 of it) ) else (\"Wagga\") ) ) of (elements of intersection"
    " of ((sets of items 0 of (computers of it, values whose (not(it as lowercase = \"<none>\")"
    " ) of it) of results of bes property  \"user name\")),  bes property \"user name\" )))"
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

class BigFixClient:
    """Fetches logged-on computer/user pairs from the BigFix REST API.

    Authenticates via HTTP Basic Auth (D-02).  Issues a single POST to
    ``/api/query`` with the verbatim D-04 relevance expression (D-03).
    Parses the BESAPI XML response (D-01), filters Wagga entries (D-05),
    and retries transient HTTP failures with exponential backoff (D-08).

    The API token is stored only on the ``requests.Session`` auth tuple and
    is never written to any log message or ctx dict (NFR-03.1, T-02-03a).

    Args:
        base_url:   BigFix Root Server API base URL, e.g.
                    ``"https://bigfix.example.com:52311/api"``.
        username:   Windows service account name (plain format, no DOMAIN\\
                    prefix), e.g. ``"svc_bigfix_rolesync"`` (D-02).
        api_token:  Windows account password / API token (D-02).
        ssl_verify: Whether to verify the TLS certificate (D-06).  Defaults
                    to ``True``; set ``False`` for self-signed certs.
        timeout:    Per-request timeout in seconds (default 30).
    """

    def __init__(
        self,
        base_url: str,
        username: str,
        api_token: str,
        ssl_verify: bool = True,
        timeout: int = 30,
    ) -> None:
        self._base_url: str = base_url.rstrip("/")
        self._timeout: int = timeout
        self._logger = LoggerFactory.get_logger("ingest.bigfix")

        # Build the session with Basic Auth — token never referenced again
        # after this point so it cannot leak into log ctx dicts.
        self._session: requests.Session = requests.Session()
        self._session.auth = (username, api_token)  # Basic Auth on every request
        self._session.verify = ssl_verify

        # T-02-03b: warn the operator when SSL verification is disabled.
        if not ssl_verify:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            self._logger.warning(
                "SSL verification disabled",
                extra={"ctx": {"ssl_verify": False}},
            )

    def fetch(self) -> list[dict]:
        """Return logged-on computer/user pairs from BigFix.

        Calls ``/api/query`` with the D-04 relevance expression, parses the
        BESAPI XML response, filters Wagga entries, and returns a flat list of
        records with keys: ``computer_id``, ``computer_name``, ``user_name``,
        ``snapshot_date``.

        Returns:
            List of dicts, one per (computer_id, user_name) pair.  ``computer_name``
            is always ``None`` because the D-04 relevance does not return names.

        Raises:
            requests.HTTPError: On a non-retryable (4xx) HTTP error.
            requests.Timeout: After all retry attempts are exhausted.
            requests.ConnectionError: After all retry attempts are exhausted.
        """
        snapshot_date = datetime.date.today()
        xml_text = self._with_retry(self._post_query)
        return self._parse_besapi(xml_text, snapshot_date)

    # ---------------------------------------------------------------------------
    # Internal helpers
    # ---------------------------------------------------------------------------

    def _post_query(self) -> str:
        """POST the D-04 relevance to /api/query and return the raw XML text.

        Note: If a live server requires GET instead of POST, switch to:
            self._session.get(url, params={"relevance": RELEVANCE_EXPR}, timeout=...)
        (RESEARCH.md Open Questions Q1 — resolved as POST; operator can flip here.)
        """
        url = f"{self._base_url}/query"
        response = self._session.post(
            url,
            data={"relevance": RELEVANCE_EXPR},
            timeout=self._timeout,
        )
        response.raise_for_status()
        return response.text

    def _with_retry(self, fn):  # type: ignore[return]
        """Execute *fn()* with exponential backoff retry.

        Retries on: ``requests.Timeout``, ``requests.ConnectionError``,
        ``requests.HTTPError`` with status >= 500.  Raises immediately on
        4xx responses — they will not self-resolve (Pitfall 7, D-08).

        Backoff schedule: 1s after attempt 1, 2s after attempt 2 (max 60s).
        Max 3 attempts total.

        Args:
            fn: Zero-argument callable that may raise a ``requests`` exception.

        Returns:
            The return value of *fn()* on success.

        Raises:
            The last caught exception when all attempts are exhausted.
        """
        max_attempts = 3
        last_exc: Exception | None = None

        for attempt in range(max_attempts):
            try:
                return fn()
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_exc = exc
                if attempt < max_attempts - 1:
                    delay = min(1 * (2 ** attempt), 60)  # 1s, 2s, capped at 60s
                    self._logger.warning(
                        "BigFix API request failed, retrying",
                        extra={
                            "ctx": {
                                "attempt": attempt + 1,
                                "max_attempts": max_attempts,
                                "delay_sec": delay,
                                "error": str(exc),
                            }
                        },
                    )
                    time.sleep(delay)
                else:
                    raise
            except requests.HTTPError as exc:
                # Pitfall 7: 4xx errors are not transient — raise immediately.
                if exc.response is not None and exc.response.status_code < 500:
                    raise
                last_exc = exc
                if attempt < max_attempts - 1:
                    delay = min(1 * (2 ** attempt), 60)
                    self._logger.warning(
                        "BigFix API request failed (5xx), retrying",
                        extra={
                            "ctx": {
                                "attempt": attempt + 1,
                                "max_attempts": max_attempts,
                                "delay_sec": delay,
                                "error": str(exc),
                                "status_code": exc.response.status_code if exc.response else None,
                            }
                        },
                    )
                    time.sleep(delay)
                else:
                    raise

        # Should not be reached — loop always raises on last attempt
        if last_exc is not None:  # pragma: no cover
            raise last_exc

    def _parse_besapi(
        self, xml_text: str, snapshot_date: datetime.date
    ) -> list[dict]:
        """Parse a BESAPI XML tuple response into a flat list of records.

        Each ``<Tuple>`` must have exactly 2 ``<Answer>`` children:
          - answers[0].text → computer_id (integer as string)
          - answers[1].text → pipe-delimited usernames or "Wagga"

        Wagga entries are filtered at two levels (D-05):
          1. Tuple-level: skip entire tuple if ``usernames_raw == "Wagga"``
          2. Split-level: skip any individual username == "Wagga" after splitting

        Args:
            xml_text:      Raw BESAPI XML string from the BigFix API.
            snapshot_date: Date to stamp on every returned record.

        Returns:
            List of dicts with keys: computer_id, computer_name (None),
            user_name, snapshot_date.
        """
        root = ET.fromstring(xml_text)
        records: list[dict] = []

        for tuple_elem in root.findall(".//Tuple"):
            answers = tuple_elem.findall("Answer")
            # T-02-03c: arity guard — skip malformed tuples
            if len(answers) != 2:
                continue

            computer_id = (answers[0].text or "").strip()
            usernames_raw = (answers[1].text or "").strip()

            # D-05: filter Wagga placeholder at tuple level
            if not usernames_raw or usernames_raw == "Wagga":
                continue

            # Expand pipe-separated usernames; filter Wagga at split level (D-05)
            for username in usernames_raw.split("|"):
                username = username.strip()
                if username and username != "Wagga":
                    records.append(
                        {
                            "computer_id": computer_id,
                            "computer_name": None,  # D-04 does not return names
                            "user_name": username,
                            "snapshot_date": snapshot_date,
                        }
                    )

        # Pitfall 2: warn when zero pairs returned — may indicate a query problem
        if not records:
            self._logger.warning(
                "BigFix query returned zero pairs",
                extra={"ctx": {"hint": "verify D-04 relevance expression and server connectivity"}},
            )

        return records
