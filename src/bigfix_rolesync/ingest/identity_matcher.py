"""Identity matching for BigFix-RoleSync.

Resolves BigFix plain usernames to Axonious user records using a
three-strategy cascade (first positive match wins).  Writes unresolvable
usernames to the ``stg_unmatched`` DuckDB table via the shared connection.

Design decisions (02-CONTEXT.md):
  D-10  Three match strategies in priority order:
        1. userId column in Axonious (direct match)
        2. email prefix — strip @domain from 'email' column
        3. Entra ID prefix — strip @domain from 'entraid' column
  D-11  Matching is case-sensitive — do NOT lowercase either side.
  D-12  'Wagga' placeholder is filtered upstream; defensive guard skips it here.
  D-13  Unmatched usernames are bulk-inserted into stg_unmatched via executemany;
        no WARNING is logged per individual miss (service accounts expected).
"""

from __future__ import annotations

import datetime

import duckdb

from bigfix_rolesync.logging.setup import LoggerFactory


class IdentityMatcher:
    """Three-strategy case-sensitive identity resolution.

    For each BigFix row, try matching the username against Axonious records
    in priority order (D-10):
      1. Exact userId match
      2. Email prefix match (strip @domain)
      3. Entra ID prefix match (strip @domain)

    The first positive match wins; unmatched usernames are bulk-inserted
    into ``stg_unmatched`` (D-13).

    Uses the shared DuckDB connection injected via :meth:`match` — never
    calls ``duckdb.connect()`` (D-16 single-connection rule).
    """

    def __init__(self) -> None:
        self._logger = LoggerFactory.get_logger("ingest.identity")

    def match(
        self,
        conn: duckdb.DuckDBPyConnection,
        bigfix_rows: list[dict],
        axonious_rows: list[dict],
    ) -> None:
        """Resolve BigFix usernames against Axonious via three-strategy cascade.

        Writes all unresolved (computer_id, username, reason, date) tuples to
        ``stg_unmatched`` using ``executemany`` for efficiency.

        Duplicate unmatched usernames are deduped (one ``stg_unmatched`` row
        per unique unmatched username — the first computer_id wins).

        Args:
            conn: The shared in-memory DuckDB connection (D-16).  Must already
                  have ``stg_unmatched`` table created by
                  :meth:`~bigfix_rolesync.ingest.staging.StagingManager.create_tables`.
            bigfix_rows: Records from
                         :meth:`~bigfix_rolesync.ingest.bigfix_client.BigFixClient.fetch`.
                         Each dict has ``computer_id``, ``user_name``,
                         ``snapshot_date`` (and ``computer_name`` which may be
                         ``None``).
            axonious_rows: Records from
                           :meth:`~bigfix_rolesync.ingest.axonious_parser.AxoniousParser.parse`.
                           Each dict has at minimum ``userId``, ``email``,
                           ``entraid``.

        Returns:
            None.  Side effect: rows written to ``stg_unmatched`` for all
            usernames not resolved by any strategy.
        """
        today = datetime.date.today()

        # Build O(1) lookup dicts per strategy — case-sensitive keys (D-11)
        by_userId: dict[str, dict] = {
            r["userId"]: r
            for r in axonious_rows
            if r.get("userId")
        }
        by_email_prefix: dict[str, dict] = {
            r["email"].split("@")[0]: r
            for r in axonious_rows
            if r.get("email")
        }
        by_entraid_prefix: dict[str, dict] = {
            r["entraid"].split("@")[0]: r
            for r in axonious_rows
            if r.get("entraid")
        }

        unmatched: list[tuple] = []
        seen_usernames: set[str] = set()  # dedup — one stg_unmatched row per username

        for row in bigfix_rows:
            username: str = row["user_name"]

            # D-12: defensive guard — Wagga should have been filtered upstream
            if username == "Wagga":
                continue

            # Dedup: already processed this username
            if username in seen_usernames:
                continue

            # D-10: try strategies in priority order (case-sensitive, D-11)
            matched = (
                by_userId.get(username)
                or by_email_prefix.get(username)
                or by_entraid_prefix.get(username)
            )

            if not matched:
                # D-13: collect unmatched — no WARNING per miss
                unmatched.append(
                    (row["computer_id"], username, "no_match", today)
                )
                seen_usernames.add(username)

        # D-13: bulk-insert unmatched in one executemany call (not per-row)
        if unmatched:
            conn.executemany(
                "INSERT INTO stg_unmatched VALUES (?, ?, ?, ?)",
                unmatched,
            )

        # One INFO summary log — not one per miss (D-13)
        self._logger.info(
            "Identity matching complete",
            extra={
                "ctx": {
                    "bigfix_rows": len(bigfix_rows),
                    "axonious_rows": len(axonious_rows),
                    "unmatched": len(unmatched),
                }
            },
        )
