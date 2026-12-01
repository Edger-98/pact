import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(api_client):
    return api_client("admin")


def upload(client, source, activate=False):
    return client.post("/v1/policies", {"source": source, "activate": activate}, format="json")


def test_upload_list_and_fetch(admin, lending_source):
    response = upload(admin, lending_source)
    assert response.status_code == 201
    assert response.json()["is_active"] is False

    listed = admin.get("/v1/policies").json()
    assert [(p["policy_id"], p["version"]) for p in listed] == [("lending-baseline", "2026.12.1")]
    detail = admin.get("/v1/policies/lending-baseline/2026.12.1").json()
    assert detail["source"] == lending_source


def test_invalid_policy_is_rejected_with_the_reason(admin):
    response = upload(admin, 'policy: p\nversion: "1"\nrules: []')
    assert response.status_code == 400
    assert "non-empty list" in response.json()["source"][0]


def test_duplicate_version_conflicts(admin, lending_source):
    upload(admin, lending_source)
    assert upload(admin, lending_source).status_code == 409


def test_activate_and_deactivate_change_what_the_gate_uses(admin, api_client, lending_source):
    pipeline = api_client("gate")
    step = {
        "pipeline": "loans",
        "step": "score",
        "context": {
            "step": {"kind": "inference"},
            "model": {"id": "credit-risk-v7", "features": []},
        },
    }
    upload(admin, lending_source)
    assert pipeline.post("/v1/gate", step, format="json").json()["allowed"] is False

    activated = admin.post("/v1/policies/lending-baseline/2026.12.1/activate")
    assert activated.json()["is_active"] is True
    assert pipeline.post("/v1/gate", step, format="json").json()["allowed"] is True
    assert admin.get("/v1/policies", {"active": "true"}).json()[0]["version"] == "2026.12.1"

    admin.post("/v1/policies/lending-baseline/deactivate")
    assert pipeline.post("/v1/gate", step, format="json").json()["allowed"] is False


def test_policy_management_needs_admin_scope(api_client, lending_source):
    assert upload(api_client("gate", "watch", "read"), lending_source).status_code == 403
