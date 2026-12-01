from pathlib import Path

import pytest

EXAMPLE_POLICY = (Path(__file__).parents[2] / "policies/examples/lending-baseline.yaml").read_text()


@pytest.fixture
def lending_source():
    return EXAMPLE_POLICY
