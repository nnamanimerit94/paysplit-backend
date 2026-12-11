import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.db import Base, Database
from app.finance import FinanceError, claim_jobs
from app.models import User
from app.money import create_collection, get_collection
from app.providers import ProviderError, VirtualAccount
from app.provisioning import attach_verified_account, find_provisioning


class FakePaystack:
    def __init__(self) -> None:
        self.customer_code = f"CUS_{uuid4().hex}"
        self.account = VirtualAccount(
            uuid4().hex, self.customer_code, f"{uuid4().int % 10**10:010d}", "Sandbox", "Test Bank"
        )
        self.customer_calls = 0
        self.account_calls = 0
        self.error_at = None
        self.entered = Event()
        self.release: Event | None = None

    def create_customer(self, *_args) -> str:
        self.customer_calls += 1
        self.entered.set()
        if self.release is not None and not self.release.wait(timeout=10):
            raise AssertionError("test failed to release blocked provider")
        if self.error_at == "customer":
            raise ProviderError("controlled unknown customer outcome")
        return self.customer_code

    def create_collection_account(self, customer_code: str) -> VirtualAccount:
        assert customer_code == self.customer_code
        self.account_calls += 1
        if self.error_at == "account":
            raise ProviderError("controlled unknown account outcome")
        return self.account


@pytest.fixture
def setup(monkeypatch):
    database_url = os.getenv("TEST_DATABASE_URL", "sqlite://")
    db = Database(database_url)
    if database_url.startswith("sqlite"):
        Base.metadata.create_all(db.engine)
    with db.session.begin() as session:
        user = User(auth_subject=uuid4().hex, kyc_status="verified")
        session.add(user)
        session.flush()
        user_id = user.id
    fake = FakePaystack()
    monkeypatch.setattr("app.money.paystack", lambda: fake)
    monkeypatch.setattr("app.money.env", lambda key: "example.test" if key.endswith("DOMAIN") else "fixture")
    return db, user_id, fake


def _post(db, user_id):
    with db.session() as session:
        return create_collection(session.get(User, user_id), session)


def test_existing_account_is_returned_without_new_submission(setup):
    db, user_id, fake = setup
    assert _post(db, user_id) == _post(db, user_id)
    assert (fake.customer_calls, fake.account_calls) == (1, 1)
    with db.session() as session:
        assert find_provisioning(session, user_id).status == "done"


def test_unknown_customer_outcome_retains_guard(setup):
    db, user_id, fake = setup
    fake.error_at = "customer"
    with pytest.raises(HTTPException) as first:
        _post(db, user_id)
    assert first.value.status_code == 502
    with pytest.raises(HTTPException) as repeat:
        _post(db, user_id)
    assert repeat.value.status_code == 409
    assert (fake.customer_calls, fake.account_calls) == (1, 0)
    with db.session() as session:
        job = find_provisioning(session, user_id)
        assert job.payload == {"phase": "customer_unconfirmed"}
        with pytest.raises(HTTPException) as status:
            get_collection(session.get(User, user_id), session)
        assert status.value.detail == {"code": "collection_provisioning_already_started"}
    assert claim_jobs(db, kinds=["collection_provision"], limit=10) == []


def test_unknown_account_outcome_only_accepts_verified_matching_recovery(setup):
    db, user_id, fake = setup
    fake.error_at = "account"
    with pytest.raises(HTTPException) as timeout:
        _post(db, user_id)
    assert timeout.value.status_code == 502
    with pytest.raises(HTTPException) as repeat:
        _post(db, user_id)
    assert repeat.value.status_code == 409
    wrong_account = VirtualAccount("wrong", "CUS_other", "0000000002", "Unmatched", "Test Bank")
    with db.session() as session, pytest.raises(FinanceError, match="state_conflict"):
        attach_verified_account(session, user_id, wrong_account)

    with db.session() as session:
        attached = attach_verified_account(session, user_id, fake.account)
        assert attached.provider_customer_code == fake.customer_code
        assert attach_verified_account(session, user_id, fake.account).id == attached.id
        assert find_provisioning(session, user_id).status == "done"
    assert _post(db, user_id)["account_number"] == fake.account.account_number
    assert (fake.customer_calls, fake.account_calls) == (1, 1)


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL", "").startswith("postgres"), reason="requires PostgreSQL")
def test_concurrent_request_does_not_submit_or_wait_on_provider_call(setup):
    db, user_id, fake = setup
    fake.release = Event()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(_post, db, user_id)
        try:
            assert fake.entered.wait(timeout=10)
            second = pool.submit(_post, db, user_id)
            with pytest.raises(HTTPException) as duplicate:
                second.result(timeout=5)
            assert duplicate.value.status_code == 409
        finally:
            fake.release.set()
        assert first.result(timeout=10)["account_number"] == fake.account.account_number
    assert (fake.customer_calls, fake.account_calls) == (1, 1)
