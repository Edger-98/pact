import pytest
from django.db import IntegrityError

from pact.policy import PolicyError
from pact_service.policies.models import PolicyVersion
from pact_service.policies.services import (
    activate_version,
    active_policies,
    deactivate_policy,
    save_policy,
)

pytestmark = pytest.mark.django_db


def bump(source, version):
    return source.replace('version: "2026.12.1"', f'version: "{version}"')


def test_save_validates_and_stores_digest(lending_source):
    stored = save_policy(lending_source)
    assert stored.policy_id == "lending-baseline"
    assert stored.digest.startswith("sha256:")
    assert not stored.is_active
    assert active_policies() == []


def test_invalid_or_unknown_check_is_rejected(lending_source):
    with pytest.raises(PolicyError):
        save_policy("policy: [broken")
    with pytest.raises(PolicyError, match="unknown checks"):
        save_policy(lending_source.replace("pact.model_in_register", "pact.not_a_check"))
    assert PolicyVersion.objects.count() == 0


def test_versions_are_unique(lending_source):
    save_policy(lending_source)
    with pytest.raises(IntegrityError):
        save_policy(lending_source)


def test_activating_a_new_version_retires_the_old_one(lending_source):
    first = save_policy(lending_source, activate=True)
    second = save_policy(bump(lending_source, "2026.12.2"), activate=True)
    first.refresh_from_db()
    assert not first.is_active and second.is_active
    assert [p.version for p in active_policies()] == ["2026.12.2"]
    activate_version(first)
    assert [p.version for p in active_policies()] == ["2026.12.1"]


def test_deactivate(lending_source):
    save_policy(lending_source, activate=True)
    assert deactivate_policy("lending-baseline") == 1
    assert active_policies() == []


def test_saved_versions_are_immutable(lending_source):
    stored = save_policy(lending_source)
    stored.source = stored.source.replace("SSNs may not", "SSNs may")
    with pytest.raises(ValueError, match="immutable"):
        stored.save()
