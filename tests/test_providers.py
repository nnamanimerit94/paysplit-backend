"""These tests simulate provider responses at the HTTP boundary."""

import hmac
import json
from datetime import UTC, datetime

import httpx
import pytest

from app.providers import Deposit, Dojah, Paystack, ProviderError, Resend

PAYSTACK_KEY = "sk_test_fixture"
WEBHOOK_SECRET = "whsec_fixture"
REFERENCE = "paysplit-reference-123"
RECIPIENT = "RCP_fixture"


def test_paystack_rejects_live_key():
    with pytest.raises(ProviderError, match="test credentials"):
        Paystack("sk_live_fixture")


def test_signed_paystack_webhook_validates_bytes_and_freshness():
    body = b'{"event": "charge.success"}'
    timestamp = 1_700_000_000
    secret = WEBHOOK_SECRET.encode()
    signature = hmac.digest(secret, f"{timestamp}.".encode() + body, "sha512").hex()
    headers = {"Paystack-Signature": f"t={timestamp},v1=key:{signature}"}
    paystack = Paystack(PAYSTACK_KEY, webhook_secret=WEBHOOK_SECRET)
    assert paystack.verify_webhook(body, headers, now=timestamp + 5)
    assert not paystack.verify_webhook(body, headers, now=timestamp + 301)
    assert not paystack.verify_webhook(b'{"event":"charge.success"}', headers, now=timestamp)


def test_paystack_webhook_does_not_downgrade():
    body = b"{}"
    legacy = hmac.digest(PAYSTACK_KEY.encode(), body, "sha512").hex()
    assert Paystack(PAYSTACK_KEY).verify_webhook(body, {"X-Paystack-Signature": legacy})
    for secret in ("", WEBHOOK_SECRET):
        paystack = Paystack(PAYSTACK_KEY, webhook_secret=secret)
        assert not paystack.verify_webhook(
            body, {"X-Paystack-Signature": legacy, "Paystack-Signature": "invalid"}
        )


def test_verified_paystack_deposit_has_strict_amount_and_receiver_binding():
    def response(request):
        assert request.url.path == f"/transaction/verify/{REFERENCE}"
        assert request.headers["authorization"] == f"Bearer {PAYSTACK_KEY}"
        return httpx.Response(200, json={"status": True, "data": data})

    data = {
        "domain": "test", "status": "success", "currency": "NGN", "reference": REFERENCE,
        "id": 123,
        "amount": 12300, "fees": 10, "paid_at": "2025-12-09T14:15:16+01:00",
        "authorization": {"channel": "dedicated_nuban", "receiver_bank_account_number": "0123456789"},
        "customer": {"customer_code": "CUS_fixture"},
    }
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        paystack = Paystack(PAYSTACK_KEY, client=client)
        deposit = paystack.verify_deposit(REFERENCE)
        assert deposit.account_number == "0123456789"
        assert deposit.customer_code == "CUS_fixture"
        assert (deposit.amount, deposit.fees) == (12300, 10)
        assert deposit.paid_at.tzinfo is UTC
        for invalid_data in ({"amount": True}, {"currency": "USD"}, {"domain": "live"},
                             {"authorization": {"channel": "card"}}):
            original = data.copy()
            data.update(invalid_data)
            with pytest.raises(ProviderError):
                paystack.verify_deposit(REFERENCE)
            data.update(original)


def test_paystack_funding_requires_a_matching_balance_credit():
    def response(request):
        assert request.url.path == "/balance/ledger"
        return httpx.Response(200, json={"status": True, "data": entries})

    deposit = Deposit(REFERENCE, 12300, 10, "0123456789", "CUS_fixture", datetime.now(UTC), 123)
    credit = {
        "domain": "test", "currency": "NGN", "model_responsible": "Transaction",
        "model_row": 123, "difference": 12290,
    }
    entries = [{**credit, "model_row": 456}]
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        paystack = Paystack(PAYSTACK_KEY, client=client)
        assert not paystack.deposit_funds_available(deposit)
        entries.append(credit)
        assert paystack.deposit_funds_available(deposit)
        entries.append({**credit, "difference": -12290})
        assert not paystack.deposit_funds_available(deposit)


def test_paystack_dva_uses_only_test_bank():
    def response(request):
        assert request.url.path == "/dedicated_account"
        assert json.loads(request.content) == {"customer": "CUS_fixture", "preferred_bank": "test-bank"}
        return httpx.Response(200, json={"status": True, "data": {
            "id": 100, "currency": "NGN", "account_number": "0123456789",
            "account_name": "Fixture", "assigned": True, "active": True,
            "customer": {"customer_code": "CUS_fixture"},
            "bank": {"name": "Test Bank", "slug": "test-bank"},
        }})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        account = Paystack(PAYSTACK_KEY, client=client).create_collection_account("CUS_fixture")
    assert account.id == "100"
    assert account.bank_name == "Test Bank"


def test_transfer_uses_same_reference_for_post_and_verification():
    requests = []

    def response(request):
        requests.append(request.url.path)
        data = {
            "domain": "test", "reference": REFERENCE, "amount": 12300, "source": "balance",
            "currency": "NGN",
        }
        if request.method == "POST":
            assert json.loads(request.content) == {
                "reference": REFERENCE, "source": "balance", "amount": 12300,
                "recipient": RECIPIENT, "currency": "NGN",
            }
            data.update(recipient=123, status="pending")
        else:
            data.update(recipient={"recipient_code": RECIPIENT}, status="success", fee_charged=10)
        return httpx.Response(200, json={"status": True, "data": data})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        paystack = Paystack(PAYSTACK_KEY, client=client)
        assert paystack.initiate_transfer(REFERENCE, 12300, RECIPIENT).status == "pending"
        transfer = paystack.verify_transfer(REFERENCE)
    assert requests == ["/transfer", f"/transfer/verify/{REFERENCE}"]
    assert (transfer.status, transfer.recipient_code, transfer.fees) == ("success", RECIPIENT, 10)


def test_provider_error_does_not_expose_payload_and_does_not_retry_transfer_post():
    requests = []

    def response(request):
        requests.append(request.method)
        return httpx.Response(500, json={"message": "sensitive provider data"})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        paystack = Paystack(PAYSTACK_KEY, client=client)
        with pytest.raises(ProviderError) as caught:
            paystack.initiate_transfer(REFERENCE, 12300, RECIPIENT)
    assert requests == ["POST"]
    assert caught.value.status_code == 500
    assert "sensitive provider data" not in str(caught.value)


def test_dojah_requires_successful_id_and_liveness_on_server_verification():
    def response(request):
        assert request.url.host == "sandbox.dojah.io"
        assert request.url.params["reference_id"] == REFERENCE
        assert request.headers["authorization"] == "private-fixture"
        return httpx.Response(200, json=data)

    data = {
        "reference_id": REFERENCE, "widget_id": "widget", "verification_status": "Completed",
        "status": True, "data": {
            "selfie": {"status": True},
            "government_data": {"status": True, "data": {"nin": {"entity": {"fixture": True}}}},
        },
    }
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        dojah = Dojah("app", "private-fixture", "widget", public_key="public-fixture", client=client)
        config = dojah.widget_config(REFERENCE)
        assert config["p_key"] == "public-fixture"
        assert "private-fixture" not in str(config)
        assert dojah.verify_status(REFERENCE).status == "verified"
        data["data"]["selfie"]["status"] = False
        assert dojah.verify_status(REFERENCE).status == "failed"
        data["verification_status"] = "Pending"
        assert dojah.verify_status(REFERENCE).status == "pending"
        data["widget_id"] = "foreign-widget"
        with pytest.raises(ProviderError):
            dojah.verify_status(REFERENCE)


def test_dojah_hmac_binds_exact_payload():
    body = b'{"status":false}'
    dojah = Dojah("app", "private-fixture", "widget", webhook_secret=WEBHOOK_SECRET)
    signature = hmac.digest(WEBHOOK_SECRET.encode(), body, "sha256").hex()
    assert dojah.verify_webhook(body, {"X-Dojah-Signature": signature})
    assert not dojah.verify_webhook(b'{"status":true}', {"X-Dojah-Signature": signature})
    assert not dojah.verify_webhook(body, {"X-Dojah-Signature-V2": signature})


def test_resend_uses_durable_notification_id_as_request_key():
    def response(request):
        assert request.url.host == "api.resend.com"
        assert request.headers["idempotency-key"] == "notification-123"
        assert json.loads(request.content)["to"] == ["recipient@example.test"]
        return httpx.Response(200, json={"id": "email-fixture"})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        resend = Resend("re_fixture", "PaySplit <sender@example.test>", client=client)
        result = resend.send_email("recipient@example.test", "Split completed", "See PaySplit.",
                                   "notification-123")
    assert result == "email-fixture"


def test_paystack_refund_requeries_processed_test_rows_for_same_dva_transaction():
    transaction = {
        "domain": "test", "status": "reversed", "currency": "NGN", "reference": REFERENCE,
        "id": 123, "amount": 12_300, "fees": 10, "paid_at": "2025-12-09T14:15:16+01:00",
        "authorization": {"channel": "dedicated_nuban", "receiver_bank_account_number": "0123456789"},
        "customer": {"customer_code": "CUS_fixture"},
    }
    row = {
        "id": 57, "transaction": 123, "reference": "refund-fixture", "amount": 500,
        "domain": "test", "currency": "NGN", "status": "processed",
        "refunded_at": "2025-12-10T14:15:16+01:00",
    }

    def response(request):
        assert request.method == "GET"
        if request.url.path.startswith("/transaction/verify/"):
            return httpx.Response(200, json={"status": True, "data": transaction})
        assert request.url.path == "/refund"
        assert request.url.params["transaction"] == "123"
        assert request.url.params["reference"] == "refund-fixture"
        return httpx.Response(200, json={"status": True, "data": [row]})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        provider = Paystack(PAYSTACK_KEY, client=client)
        refund, = provider.verify_refunds(REFERENCE, "refund-fixture")
        assert (refund.reference, refund.amount, refund.refunded_at.tzinfo) == ("57", 500, UTC)
        for mismatch in ({"domain": "live"}, {"transaction": 124}, {"status": "processing"}, {"amount": 12_301}):
            original = row.copy()
            row.update(mismatch)
            with pytest.raises(ProviderError):
                provider.verify_refunds(REFERENCE, "refund-fixture")
            row.update(original)


def test_collection_recovery_reads_existing_test_account_and_matches_customer():
    def response(request):
        assert request.method == "GET"
        assert request.url.path == "/dedicated_account/100"
        return httpx.Response(200, json={"status": True, "data": {
            "id": 100, "currency": "NGN", "account_number": "0123456789",
            "account_name": "Fixture", "assigned": True, "active": True,
            "customer": {"customer_code": "CUS_fixture"},
            "bank": {"name": "Test Bank", "slug": "test-bank"},
        }})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        provider = Paystack(PAYSTACK_KEY, client=client)
        assert provider.verify_collection_account("100", "CUS_fixture").id == "100"
        with pytest.raises(ProviderError):
            provider.verify_collection_account("100", "CUS_other")
