import pact


def test_version_is_exposed():
    assert pact.__version__.startswith("0.1.0")
