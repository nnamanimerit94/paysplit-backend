"""Exercise the mounted webhook route with a local signature fixture."""
import hmac

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.db import Base
from app.main import create_app
from app.models import Job, ProviderEvent
from app.providers import Paystack


def test_paystack_webhook_authentication_durable_ack_and_deduplication(monkeypatch):
    test_key = "sk_test_" + "localfixture"
    monkeypatch.setattr("app.money.paystack", lambda: Paystack(test_key))
    app = create_app(Settings(database_url="sqlite://"))
    Base.metadata.create_all(app.state.db.engine)
    body = b'{"event":"charge.success","data":{"reference":"deposit-fixture","amount":60000000}}'
    signature = hmac.digest(test_key.encode(), body, "sha512").hex()
    with TestClient(app) as client:
        url = "/api/v1/webhooks/paystack"
        assert client.post(url, content=body, headers={"X-Paystack-Signature": "invalid"}).status_code == 401
        with app.state.db.session() as session:
            assert session.scalar(select(ProviderEvent)) is None
        for _ in range(2):
            response = client.post(url, content=body, headers={"X-Paystack-Signature": signature})
            assert response.status_code == 200
        with app.state.db.session() as session:
            event = session.scalars(select(ProviderEvent)).one()
            job = session.scalars(select(Job)).one()
            assert event.payload == {"amount": 60000000}
            assert job.reference == str(event.id)
            assert job.kind == "provider_event"


def test_paystack_refund_ingress_does_not_persist_customer_data_or_trust_amount(monkeypatch):
    import json

    test_key = "sk_test_" + "localfixture"
    monkeypatch.setattr("app.money.paystack", lambda: Paystack(test_key))
    app = create_app(Settings(database_url="sqlite://"))
    Base.metadata.create_all(app.state.db.engine)
    data = {
        "domain": "test", "currency": "NGN", "transaction_reference": "deposit-fixture",
        "refund_reference": "refund-fixture", "amount": "500", "customer": {"email": "fixture@example.test"},
    }
    with TestClient(app) as client:
        for domain, expected in (("live", 400), ("test", 200), ("test", 200)):
            body = json.dumps({"event": "refund.processed", "data": {**data, "domain": domain}}).encode()
            signature = hmac.digest(test_key.encode(), body, "sha512").hex()
            response = client.post("/api/v1/webhooks/paystack", content=body,
                                   headers={"X-Paystack-Signature": signature})
            assert response.status_code == expected
        with app.state.db.session() as session:
            event = session.scalars(select(ProviderEvent)).one()
            assert event.provider_reference == "deposit-fixture"
            assert event.payload == {"refund_reference": "refund-fixture"}
