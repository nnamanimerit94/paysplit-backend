from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app import runtime
from app.db import Base, Database
from app.finance import FinanceError, FinanceService, record_provider_event
from app.models import CollectionAccount, Job, PayInRefund, User
from app.providers import Refund


def test_refund_worker_replays_verified_inbox_without_crediting_twice(monkeypatch):
    database = Database("sqlite://")
    Base.metadata.create_all(database.engine)
    now = datetime.now(UTC)
    with database.session.begin() as session:
        user = User(auth_subject="refund-test-owner")
        session.add(user)
        session.flush()
        session.add(CollectionAccount(user_id=user.id, provider="paystack", provider_account_id="fixture",
                                      account_number="0000000001", account_name="Fixture", bank_name="Fixture"))
    finance = FinanceService(database, {})
    finance.record_pay_in(provider="paystack", provider_account_id="fixture", provider_reference="test-deposit",
                          amount_kobo=1000, currency="NGN", received_at=now)
    inbound = record_provider_event(database, provider="paystack", event_key="refund-event",
                                    event_type="refund.processed", provider_reference="test-deposit",
                                    payload={"refund_reference": "provider-refund"})
    with pytest.raises(FinanceError, match="provider_event_not_eligible"):
        runtime.request_event_reconciliation(database, inbound.id)
    with database.session.begin() as session:
        source = session.scalar(select(Job).where(Job.kind == "provider_event"))
        source.status = "failed"

    class RefundProvider:
        def verify_refunds(self, transaction_reference, refund_reference):
            assert (transaction_reference, refund_reference) == ("test-deposit", "provider-refund")
            return [Refund("42", 200, now)]

    monkeypatch.setattr(runtime, "paystack", RefundProvider)
    runtime.request_event_reconciliation(database, inbound.id)
    runtime.request_event_reconciliation(database, inbound.id)
    # The confirmed deposit also queues a salary-received notification.
    assert runtime.drain(database, limit=2) == 2
    runtime.request_event_reconciliation(database, inbound.id)
    runtime._provider_event(database, inbound.id)
    with database.session() as session:
        row = session.scalars(select(PayInRefund)).one()
        job = session.scalars(select(Job).where(Job.kind == "provider_event_verify")).one()
        assert job.status == "done"
        assert row.amount_kobo == 200
        assert finance.balance(user.id)["available_kobo"] == 800
