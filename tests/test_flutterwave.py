import base64
from decimal import Decimal
import hmac
import json

import httpx
import pytest

from app.flutterwave import FlutterwaveSandbox, TOKEN_URL, ngn_to_kobo
from app.flutterwave_webhook import verify_webhook
from app.providers import ProviderError


def test_v4_sandbox_only_reads_and_reuses_oauth_token():
    requests = []

    def reply(request):
        requests.append(request)
        if str(request.url) == TOKEN_URL:
            assert request.method == "POST"
            assert b"grant_type=client_credentials" in request.content
            return httpx.Response(200, json={"access_token": "fixture", "expires_in": 300})
        assert request.method == "GET"
        assert request.url.host == "developersandbox-api.flutterwave.com"
        assert request.headers["Authorization"] == "Bearer fixture"
        if request.url.path == "/wallets/balances/NGN":
            return httpx.Response(200, content=(
                b'{"status":"success","data":{"currency":"NGN","available_balance":1200.09}}'
            ))
        assert request.url.params["virtual_account_id"] == "van_fixture"
        return httpx.Response(200, json={"status": "success", "data": []})

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        provider = FlutterwaveSandbox("id", "secret", client=client)
        assert provider.available_ngn() == 120009
        with pytest.raises(ProviderError):
            provider.list_account_charges("van_bad/path")
        assert provider.list_account_charges("van_fixture") == []
    assert len(requests) == 3


@pytest.mark.parametrize("amount", [True, 1.01, Decimal("0.001"), Decimal("-1"), Decimal("Infinity"),
                                    Decimal("92233720368547758.08")])
def test_decimal_conversion_rejects_invalid_kobo(amount):
    with pytest.raises(ProviderError):
        ngn_to_kobo(amount)


def test_v4_webhook_signature_is_bound_to_exact_body():
    payload = b'{"type":"charge.completed"}'
    secret = "fixture-secret"
    signature = base64.b64encode(hmac.digest(secret.encode(), payload, "sha256")).decode("ascii")
    headers = {"Flutterwave-Signature": signature}
    assert verify_webhook(payload, headers, secret)
    assert not verify_webhook(payload + b" ", headers, secret)
    assert not verify_webhook(payload, {"verif-hash": secret}, secret)
    assert not verify_webhook(payload, {"flutterwave-signature": secret}, secret)
    assert not verify_webhook(payload, headers, "")


def test_static_provision_uses_zero_amount_and_preserves_merchant_idempotency_key():
    calls = []

    def reply(request):
        calls.append(request)
        if str(request.url) == TOKEN_URL:
            return httpx.Response(200, json={"access_token": "fixture", "expires_in": 300})
        assert request.method == "POST"
        assert request.url.host == "developersandbox-api.flutterwave.com"
        assert request.headers["X-Idempotency-Key"] == "static-fixture-reference"
        body = json.loads(request.content)
        assert body["currency"] == "NGN"
        assert body["account_type"] == "static"
        assert body["amount"] == 0
        assert "X-Scenario-Key" not in request.headers
        return httpx.Response(201, json={"status": "success", "data": {
            "id": "van_fixture",
            "reference": "static-fixture-reference",
            "customer_id": "cus_fixture",
            "account_type": "static",
            "currency": "NGN",
            "status": "active",
            "account_number": "0000000000",
        }})

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        provider = FlutterwaveSandbox("id", "secret", client=client)
        with pytest.raises(ProviderError, match="idempotency"):
            provider.create_static_account("cus_fixture", "static-fixture-reference",
                                           "bvn", "00000000000", key=None)
        assert provider.create_static_account(
            "cus_fixture", "static-fixture-reference", "bvn", "00000000000", key="static-fixture-reference",
        ) == "van_fixture"
    assert len(calls) == 2
