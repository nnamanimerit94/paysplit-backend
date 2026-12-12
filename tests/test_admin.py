from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import Beneficiary, CollectionAccount, Job, Journal, KycCheck, PayIn, User

URL = "https://admin-test.supabase.co"
PATH = "/api/v1/admin"
AMOUNT = 600_000


@pytest.fixture
def system(monkeypatch):
    signed_key = ec.generate_private_key(ec.SECP256R1())
    jwk = jwt.algorithms.ECAlgorithm.to_jwk(signed_key.public_key(), as_dict=True)
    jwk.update(kid="local-key", use="sig", alg="ES256")
    monkeypatch.setattr("app.auth.httpx.get", lambda url, **kwargs: httpx.Response(
        200, json={"keys": [jwk]}, request=httpx.Request("GET", url),
    ))
    app = create_app(Settings(database_url="sqlite://", supabase_url=URL, cors_origins=""))
    db = app.state.db
    Base.metadata.create_all(db.engine)
    admin_subject, ordinary_subject = uuid4(), uuid4()
    monkeypatch.setenv("ADMIN_AUTH_SUBJECTS", str(admin_subject))
    monkeypatch.setenv("PAYMENT_PROVIDER", "hepaid")
    monkeypatch.setenv("ADMIN_TEST_PAYIN_ENABLED", "1")
    with db.session.begin() as session:
        operator = User(auth_subject=str(admin_subject), email="operator@example.test")
        target = User(auth_subject=str(ordinary_subject), email="salary@example.test", kyc_status="verified")
        session.add_all([operator, target])
        session.flush()
        account = CollectionAccount(
            user_id=target.id, provider="hepaid", provider_account_id="test-account",
            account_number="0000000009", account_name="Salary account", bank_name="Test Bank",
        )
        beneficiary = Beneficiary(
            user_id=target.id, name="Sandbox beneficiary", bank_code="001", account_number="0000000012",
        )
        session.add_all([account, beneficiary])
        session.flush()
        user_id, account_id = target.id, account.id

    def access(subject, key="fixture-key"):
        now = datetime.now(UTC)
        token = jwt.encode({
            "iss": f"{URL}/auth/v1", "aud": "authenticated", "role": "authenticated", "sub": str(subject),
            "session_id": str(uuid4()), "iat": now - timedelta(seconds=2), "exp": now + timedelta(minutes=2),
            "user_metadata": {"role": "admin"},
        }, signed_key, "ES256", headers={"kid": "local-key"})
        return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}

    with TestClient(app) as client:
        yield client, db, user_id, account_id, access(admin_subject), access(ordinary_subject)


def test_admin_access_and_oversight_masks_bank_numbers(system):
    client, _, user_id, _, admin, regular = system
    assert client.get(f"{PATH}/overview").status_code == 401
    assert client.get(f"{PATH}/overview", headers=regular).status_code == 403
    assert client.get(f"{PATH}/users/{user_id}", headers=regular).status_code == 403
    assert client.get(f"{PATH}/users/{user_id}/beneficiaries", headers=regular).status_code == 403
    assert client.get(f"{PATH}/salary-transactions", headers=regular).status_code == 403
    overview = client.get(f"{PATH}/overview", headers=admin)
    assert overview.status_code == 200
    assert overview.json() == {
        "registered_users": 2, "verified_users": 1, "unverified_users": 1,
        "gross_confirmed_salary_kobo": 0, "refunded_salary_kobo": 0, "currency": "NGN",
    }
    users = client.get(f"{PATH}/users?search=salary", headers=admin).json()["items"]
    assert len(users) == 1
    assert users[0]["id"] == str(user_id)
    assert users[0]["salary_test_eligible"] is True
    details = client.get(f"{PATH}/users/{user_id}", headers=admin).json()
    assert details["collection_account"]["account_last_four"] == "0009"
    assert "account_number" not in details["collection_account"]
    beneficiaries = client.get(f"{PATH}/users/{user_id}/beneficiaries", headers=admin).json()["items"]
    assert beneficiaries[0]["account_last_four"] == "0012"
    assert "account_number" not in beneficiaries[0]


def test_admin_self_profile_audits_changes_through_both_entry_points(system):
    client, db, _, _, admin, regular = system
    path = f"{PATH}/me/profile"
    payload = {"first_name": "Test", "last_name": "Operator", "country_code": "NG",
               "phone_number": "+23470" + "0" * 8}
    assert client.put(path, headers=regular, json=payload).status_code == 403
    assert client.get(path, headers=admin).json()["first_name"] is None
    assert client.put(path, headers=admin, json=payload).status_code == 200
    assert client.put(path, headers=admin, json=payload).status_code == 200
    new_profile = {**payload, "first_name": "Changed"}
    assert client.put("/api/v1/me/profile", headers=admin, json=new_profile).status_code == 200
    assert client.get(path, headers=admin).json()["first_name"] == "Changed"
    with db.session() as session:
        events = session.scalars(select(Job).where(Job.kind == "admin_profile_audit")).all()
        assert len(events) == 2
        assert all(event.status == "done" and set(event.payload) == {"actor_id", "changed_fields"} for event in events)
        assert any(event.payload["changed_fields"] == ["first_name"] for event in events)


def test_admin_verification_stages_require_persisted_evidence(system):
    client, db, user_id, _, admin, _ = system
    path = f"{PATH}/users/{user_id}"
    assert client.get(path, headers=admin).json()["verification"]["liveness_status"] == "unavailable"
    with db.session.begin() as session:
        check = KycCheck(user_id=user_id, provider="prembly", status="verified", reference="fixture-check")
        session.add(check)
        session.flush()
        session.add(Job(kind="kyc_evidence", reference=str(check.id), status="done",
                        payload={"identity_reference": "fixture-id", "liveness_reference": "fixture-live"}))
    assert client.get(path, headers=admin).json()["verification"] == {
        "provider": "prembly", "identity_status": "verified", "liveness_status": "verified",
    }


def test_salary_handoff_cannot_mint_funds_or_match_twice(system, monkeypatch):
    client, db, user_id, account_id, admin, regular = system
    route = f"{PATH}/salary-test-runs"
    data = {"user_id": str(user_id), "amount_kobo": AMOUNT}
    assert client.post(route, json=data, headers=regular).status_code == 403
    monkeypatch.setenv("ADMIN_TEST_PAYIN_ENABLED", "0")
    assert client.post(route, json=data, headers=admin).status_code == 503
    monkeypatch.setenv("ADMIN_TEST_PAYIN_ENABLED", "1")
    first = client.post(route, json=data, headers=admin)
    assert first.status_code == 202
    run = first.json()
    assert run["status"] == "awaiting_provider"
    assert run["confirmed_pay_in_id"] is None
    assert run["provider_submission"] == "manual_sandbox_handoff"
    assert client.post(route, json=data, headers=admin).json()["id"] == run["id"]
    assert client.post(route, json={**data, "amount_kobo": AMOUNT+1}, headers=admin).status_code == 409

    matching = f"{route}/{run['id']}/provider-reference"
    assert client.put(matching, json={"provider_reference": "test-credit"}, headers=admin).status_code == 409
    second = client.post(route, json=data, headers={**admin, "Idempotency-Key": "another-request"}).json()
    with db.session.begin() as session:
        assert session.scalar(select(func.count(PayIn.id))) == 0
        assert session.scalar(select(func.count(Journal.id))) == 0
        assert session.get(CollectionAccount, account_id).available_kobo == 0
        session.add(PayIn(
            user_id=user_id, collection_account_id=account_id, provider="hepaid", provider_reference="test-credit",
            amount_kobo=AMOUNT, received_at=datetime.now(UTC) + timedelta(seconds=1),
        ))

    linked = client.put(matching, json={"provider_reference": "test-credit"}, headers=admin)
    assert linked.status_code == 200
    assert linked.json()["status"] == "provider_confirmed"
    assert client.put(matching, json={"provider_reference": "test-credit"}, headers=admin).status_code == 200
    other_link = f"{route}/{second['id']}/provider-reference"
    assert client.put(other_link, json={"provider_reference": "test-credit"}, headers=admin).status_code == 409
    detail = client.get(f"{route}/{run['id']}", headers=admin).json()
    assert detail["confirmed_salary"]["amount_kobo"] == AMOUNT
    assert detail["confirmed_salary"]["associated_cycle_execution"] is None
    assert client.get(f"{PATH}/salary-transactions?status=confirmed", headers=admin).json()["items"][0][
        "provider_reference"
    ] == "test-credit"


def test_salary_test_checks_kyc_and_active_account(system):
    client, db, user_id, account_id, admin, _ = system
    route = f"{PATH}/salary-test-runs"
    data = {"user_id": str(user_id), "amount_kobo": AMOUNT}
    with db.session.begin() as session:
        session.get(User, user_id).kyc_status = "unverified"
    rejected = client.post(route, json=data, headers=admin)
    assert rejected.status_code == 409
    assert rejected.json()["detail"]["code"] == "verification_required"
    with db.session.begin() as session:
        session.get(User, user_id).kyc_status = "verified"
        session.get(CollectionAccount, account_id).status = "pending"
    rejected = client.post(route, json=data, headers=admin)
    assert rejected.status_code == 409
    assert rejected.json()["detail"]["code"] == "active_collection_account_required"
    with db.session() as session:
        assert session.scalar(select(func.count(Job.id)).where(Job.kind == "admin_salary_test")) == 0
