import pytest

from pact.build_info import (
    UNKNOWN_COMMIT,
    code_commit_from_env,
    is_known,
    normalize_commit,
)

SHA1 = "0123456789abcdef0123456789abcdef01234567"
SHA256 = "ab" * 32


@pytest.mark.parametrize("raw", [SHA1, SHA256, f"  {SHA1.upper()}\n"])
def test_full_commit_ids_are_kept(raw):
    assert normalize_commit(raw) == raw.strip().lower()


@pytest.mark.parametrize("raw", [None, "", "   ", "unknown", "abc1234", SHA1 + "0", "g" * 40])
def test_anything_else_is_unknown(raw):
    assert normalize_commit(raw) == UNKNOWN_COMMIT


def test_is_known():
    assert is_known(SHA1)
    assert not is_known("unknown")
    assert not is_known(None)
    assert not is_known(SHA1.upper())


def test_reads_the_environment():
    assert code_commit_from_env({"PACT_CODE_COMMIT": SHA1}) == SHA1
    assert code_commit_from_env({}) == UNKNOWN_COMMIT
