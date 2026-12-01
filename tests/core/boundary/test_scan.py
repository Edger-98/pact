import pytest

from pact.boundary import (
    ScanError,
    classes_found,
    expand,
    find_in_text,
    redact_text,
    scan,
    scan_and_redact,
)


def test_redact_text_replaces_each_match():
    text = "Applicant 123-45-6789, email jo@example.com, card 4111111111111111."
    assert redact_text(text) == (
        "Applicant [REDACTED:ssn], email [REDACTED:email], card [REDACTED:card_number]."
    )


def test_overlaps_go_to_the_first_detector():
    # A 16-digit card number also contains runs of digits other detectors could match.
    assert [m[0] for m in find_in_text("4111-1111-1111-1111")] == ["card_number"]


def test_nested_values_are_scanned_with_paths():
    payload = {
        "applicant": {"name": "Jo", "notes": ["call 818-555-0142"]},
        "account_number": "00012345678",
        "tax_id": 123456789,
        "flags": {"ssn": ""},
        "amount": 25000,
    }
    redacted, findings = scan_and_redact(payload)
    assert [f.as_dict() for f in findings] == [
        {"data_class": "phone", "path": "applicant.notes[0]", "how": "pattern"},
        {"data_class": "account_number", "path": "account_number", "how": "field_name"},
        {"data_class": "ssn", "path": "tax_id", "how": "field_name"},
    ]
    assert redacted["applicant"]["notes"] == ["call [REDACTED:phone]"]
    assert redacted["account_number"] == "[REDACTED:account_number]"
    assert redacted["tax_id"] == "[REDACTED:ssn]"
    assert redacted["flags"] == {"ssn": ""}  # an empty value has nothing to hide
    assert redacted["amount"] == 25000
    assert payload["account_number"] == "00012345678"  # the input is not changed


def test_numbers_that_are_identifiers_are_caught():
    redacted, findings = scan_and_redact({"ref": 4111111111111111, "count": 123456789012})
    assert classes_found(findings) == ["card_number"]
    assert redacted == {"ref": "[REDACTED:card_number]", "count": 123456789012}


def test_findings_never_hold_the_value():
    findings = scan({"note": "SSN 123-45-6789"})
    assert "6789" not in repr(findings)


def test_too_deep_is_an_error():
    value: dict = {}
    cursor = value
    for _ in range(40):
        cursor["x"] = {}
        cursor = cursor["x"]
    with pytest.raises(ScanError):
        scan(value)


def test_expand_groups():
    assert expand(["government_id", "income"]) == {"ssn", "income"}
    assert "card_number" in expand(["personal"])


def test_redacting_twice_finds_nothing_new():
    once, findings = scan_and_redact({"ssn": "123-45-6789", "note": "mail jo@example.com"})
    assert len(findings) == 2
    twice, again = scan_and_redact(once)
    assert twice == once and again == []
