import pytest

from pact.boundary.detectors import (
    CARD_NUMBER,
    EMAIL,
    IP_ADDRESS,
    ROUTING_NUMBER,
    SSN,
    US_PHONE,
    aba_routing_valid,
    luhn_valid,
    ssn_valid,
)


def found(detector, text):
    return [text[start:end] for start, end in detector.find(text)]


def test_checksums():
    assert luhn_valid("4111111111111111")
    assert not luhn_valid("4111111111111112")
    assert aba_routing_valid("021000021")
    assert not aba_routing_valid("021000022")
    assert ssn_valid("123456789")
    assert not ssn_valid("666123456") and not ssn_valid("900123456")
    assert not ssn_valid("123004567") and not ssn_valid("123450000")


@pytest.mark.parametrize(
    ("detector", "text", "expected"),
    [
        (
            EMAIL,
            "contact jane.doe+loans@bank.example.com today",
            ["jane.doe+loans@bank.example.com"],
        ),
        (EMAIL, "not an email: @handle or a@b", []),
        (SSN, "SSN 123-45-6789 on file", ["123-45-6789"]),
        (SSN, "SSN 666-45-6789 is never issued", []),
        (SSN, "order 1234567890 is too long", []),
        (CARD_NUMBER, "card 4111 1111 1111 1111 exp 12/29", ["4111 1111 1111 1111"]),
        (CARD_NUMBER, "ref 4111 1111 1111 1112", []),
        (ROUTING_NUMBER, "routing 021000021", ["021000021"]),
        (ROUTING_NUMBER, "zip+4 913671234", []),
        (US_PHONE, "call (818) 555-0142 or +1 213.555.0199", ["(818) 555-0142", "+1 213.555.0199"]),
        (US_PHONE, "amount 1234567890123", []),
        (IP_ADDRESS, "from 10.20.30.40 at login", ["10.20.30.40"]),
        (IP_ADDRESS, "version 1.2.3.4.5 and 300.1.1.1", []),
    ],
)
def test_detectors(detector, text, expected):
    assert found(detector, text) == expected
