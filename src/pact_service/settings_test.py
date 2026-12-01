"""Settings for the test suite: the base settings with safe test defaults."""

import os

os.environ.setdefault("PACT_DEBUG", "true")
os.environ.setdefault("PACT_SECRET_KEY", "test-only-key")

from .settings import *  # noqa: E402, F403
