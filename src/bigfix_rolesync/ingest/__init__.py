"""Data ingestion layer for BigFix-RoleSync.

Provides AxoniousParser for the Axonious CSV pipeline.
Additional exports (BigFixClient, StagingManager, IdentityMatcher) are
added by plans 02-03 and 02-05 as they are implemented.
"""

from __future__ import annotations

from bigfix_rolesync.ingest.axonious_parser import AxoniousParser

__all__ = [
    "AxoniousParser",
]
