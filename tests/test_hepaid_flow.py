import hmac
import json
import time
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import runtime
from app.config import Settings
from app.db import Base, Database
from app.finance import FinanceError, FinanceService
from app.hepaid import HePaid
from app.main import create_app
from app.models import Beneficiary, CollectionAccount, Job, Journal, PayIn, ProviderEvent, SplitRule, TransferIntent, User, Wallet


def test_hepaid_signed_credit_requires_attributable_funds(monkeypatch):
    app = create_app(Settings(database_url="sqlite://"))
    db: Database = app.state.db
    Base.metadata.create_all(db.engine)
    secret = "whsec_fixture"
    monkeypatch.setenv("HEPAID_PROVIDER_SAVINGS", "1")
    monkeypatch.setenv("VERIFIED_CYCLE_LIMIT_KOBO", "10000")
    monkeypatch.setenv("TRANSFER_FEE_RESERVE_KOBO", "100")
    monkeypatch.setattr("app.money.hepaid", lambda: HePaid("hp_test_sk_fixture", webhook_secret=secret))
    reference = f"va-{uuid4().hex}"
    account_id = str(uuid4())
    paid_at = datetime.now(UTC)

    with db.session.begin() as session:
        user = User(auth_subject=str(uuid4()), kyc_status="verified", kyc_tier="sandbox_verified", payday=1)
        session.add(user)
        session.flush()
        user_id = user.id
        wallet = Wallet(user_id=user_id, name="Savings", provider_wallet_reference="wallet-fixture")
        beneficiary = Beneficiary(user_id=user_id, name="Approved fixture", account_number="0000000001", bank_code="035")
        session.add_all([wallet, beneficiary, CollectionAccount(
            user_id=user_id, provider="hepaid", provider_account_id=account_id, account_number="0000000002",
            account_name="Fixture", bank_name="Test",
        )])
        session.flush()
        session.add_all([
            SplitRule(user_id=user_id, name="Wallet", kind="fixed", amount_kobo=400, wallet_id=wallet.id),
            SplitRule(user_id=user_id, name="Bank", kind="fixed", amount_kobo=600, beneficiary_id=beneficiary.id),
        ])

    class Provider:
        transfers = {}
        credits = {}

        def verified_transaction(self, ref):
            assert ref == reference
            return {"virtualAccountId": account_id, "status": "Succeeded", "amountRefunded": 0,
                    "amountPaid": 2000, "amount": 2000, "feeBearer": "Organization", "fee": 30,
                    "paidAt": paid_at.isoformat()}

        def available_ngn(self):
            return 1970

        def resolve_name(self, bank, account):
            assert (bank, account) == ("035", "0000000001")
            return "FIXTURE"

        def send_transfer(self, ref, amount, bank, account, name):
            assert name == "FIXTURE"
            self.transfers[ref] = {"amount": amount, "status": "Succeeded", "fee": 60,
                                   "recipient": {"bankCode": bank, "accountNumber": account}}

        def get_transfer(self, ref):
            return self.transfers[ref]

        def credit_wallet(self, wallet, ref, amount):
            self.credits[ref] = {"wallet": wallet, "amount": amount}

        def get_wallet_credit(self, ref):
            return self.credits[ref]

    provider = Provider()
    monkeypatch.setattr(runtime, "hepaid", lambda: provider)
    event_id = str(uuid4())
    kind = "virtual_account.credited"
    body = json.dumps({"id": event_id, "type": kind, "mode": "Test", "data": {"transaction": {
        "reference": reference, "virtualAccountId": account_id, "amountPaid": 2000,
    }}}).encode()
    timestamp = str(int(time.time()))
    signature = hmac.digest(secret.encode(), timestamp.encode() + b"." + body, "sha256").hex()
    headers = {"HePaid-Signature": f"t={timestamp},v1={signature}", "HePaid-Event-Id": event_id,
               "HePaid-Event-Type": kind}
    with TestClient(app) as client:
        endpoint = "/api/v1/webhooks/hepaid"
        assert client.post(endpoint, content=body + b" ", headers=headers).status_code == 401
        assert client.post(endpoint, content=body, headers=headers).status_code == 200
        assert client.post(endpoint, content=body, headers=headers).status_code == 200
        with db.session() as session:
            event = session.scalars(select(ProviderEvent)).one()
        with pytest.raises(FinanceError, match="deposit_funding_unconfirmed"):
            runtime._provider_event(db, event.id)
        with db.session() as session:
            assert session.scalars(select(PayIn)).first() is None
            assert session.scalars(select(Journal)).first() is None
            assert session.scalars(select(Job.kind)).all() == ["provider_event"]

        # Seed a separate synthetic confirmed credit to exercise payout handling.
        service: FinanceService = runtime.finance(db)
        service.record_pay_in(provider="hepaid", provider_account_id=account_id,
                              provider_reference="local-confirmed-fixture", amount_kobo=2000,
                              fee_kobo=30, currency="NGN", received_at=paid_at)
        execution = service.execute(user_id, idempotency_key="fixture-execution")
        with db.session() as session:
            intents = list(session.scalars(select(TransferIntent).where(TransferIntent.execution_id == execution.id)))
        savings = next(intent for intent in intents if intent.provider_wallet_reference)
        bank = next(intent for intent in intents if not intent.provider_wallet_reference)
        for dispatch in (True, False):
            with pytest.raises(FinanceError, match="wallet_credit_confirmation_unavailable"):
                runtime._transfer(db, savings.provider_reference, dispatch=dispatch)
        runtime._transfer(db, bank.provider_reference, dispatch=True)
        runtime._transfer(db, bank.provider_reference, dispatch=True)
        assert len(provider.transfers) == 1
        assert not provider.credits
        balance = service.balance(user_id)
        assert balance["reserved_kobo"] >= 400
        assert balance["savings_kobo"] == 0
