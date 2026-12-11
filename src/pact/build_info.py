"""Which code is running, so every decision can name the commit that made it.

YAML policies are already traceable: each decision records the policy id,
version and digest. Python checks are code, so the way to trace them is the
git commit of the build that ran them. CI stamps that commit into the Docker
image as ``PACT_CODE_COMMIT``; this module reads and checks it.

A missing or malformed value never stops PACT from starting. The decision is
still made and logged, with the commit recorded as ``unknown``, and the
evidence report counts those decisions as a gap.
"""

from __future__ import annotations

import os
import re

UNKNOWN_COMMIT = "unknown"
COMMIT_ENV = "PACT_CODE_COMMIT"

# Git object ids: 40 hex characters for SHA-1 repositories, 64 for SHA-256.
_COMMIT_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def normalize_commit(raw: str | None) -> str:
    """Return a full lowercase commit id, or ``unknown`` if ``raw`` is not one.

    Short ids are refused on purpose: they can become ambiguous as a
    repository grows, and an auditor needs an id that points to exactly one
    commit.
    """
    value = (raw or "").strip().lower()
    return value if _COMMIT_RE.fullmatch(value) else UNKNOWN_COMMIT


def is_known(commit: str | None) -> bool:
    """True when ``commit`` is a full commit id rather than missing or unknown."""
    return commit is not None and _COMMIT_RE.fullmatch(commit) is not None


def code_commit_from_env(environ: dict[str, str] | None = None) -> str:
    """The commit stamped into this build, or ``unknown``."""
    env = os.environ if environ is None else environ
    return normalize_commit(env.get(COMMIT_ENV))
