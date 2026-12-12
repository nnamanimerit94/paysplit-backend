import json

import httpx
import pytest

from app.hepaid import HePaid, HePaidHTTPError, TEST_BASE_URL, verify_test_product
from app.providers import ProviderError


def test_hepaid_product_probe_uses_only_the_test_host_and_accepts_test_secret():
    key = "hp_test_sk_fixture"

    def reply(request):
        assert request.method == "GET"
        assert str(request.url) == f"{TEST_BASE_URL}/product"
        assert request.headers["Authorization"] == f"Bearer {key}"
        return httpx.Response(200, json={"success": True, "data": {"mode": "Test", "keyKind": "Secret"}})

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        verify_test_product(key, client=client)


@pytest.mark.parametrize("key", ["", "hp_test_pk_fixture", "hp_live_sk_fixture"])
def test_hepaid_rejects_missing_public_or_live_key_before_network(key):
    with httpx.Client(transport=httpx.MockTransport(lambda _: pytest.fail("unexpected request"))) as client:
        with pytest.raises(ProviderError, match="test secret required"):
            verify_test_product(key, client=client)


def test_hepaid_probe_does_not_accept_a_live_product_response():
    transport = httpx.MockTransport(lambda _: httpx.Response(
        200, json={"success": True, "data": {"mode": "Live", "keyKind": "Secret"}},
    ))
    with httpx.Client(transport=transport) as client:
        with pytest.raises(ProviderError, match="did not confirm"):
            verify_test_product("hp_test_sk_fixture", client=client)


def test_hepaid_collection_recovery_only_reads_exact_test_reference_and_customer():
    record = {
        "id": "provider-account", "reference": "paysplit-va-fixture",
        "mode": "Test", "status": "Active", "currency": "NGN",
        "customer": {"email": "fixture@example.test", "externalId": "fixture"},
        "accounts": [{"bankCode": "035", "accountNumber": "0000000001",
                      "accountName": "Fixture", "bankName": "Wema"}],
    }

    def reply(request):
        assert request.method == "GET"
        assert request.url.path == "/v1/virtual-accounts/paysplit-va-fixture"
        return httpx.Response(200, json={"success": True, "data": record})

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        provider = HePaid("hp_test_sk_fixture", client=client)
        result = provider.verify_collection_account("paysplit-va-fixture", "fixture", "fixture@example.test")
        assert result.id == "provider-account"
        with pytest.raises(ProviderError):
            provider.verify_collection_account("paysplit-va-fixture", "fixture", "other@example.test")
        record["mode"] = "Live"
        with pytest.raises(ProviderError):
            provider.verify_collection_account("paysplit-va-fixture", "fixture", "fixture@example.test")


def test_hepaid_error_reads_after_httpx_hook_and_logs_only_allowlisted_diagnostics(caplog):
    correlation = "88eb746e-a58f-4906-8d97-95d055e01cf9"
    private = "fixture@example.test"
    supplied_secret = "hp_test_sk_fixture"
    payload = {"success": False, "error": {
        "code": "validation_failed", "message": f"Invalid identity for {private}",
        "details": {"identity.number": [private], "customer.email": [private], private: supplied_secret},
    }}

    def reply(request):
        assert request.method == "POST"
        return httpx.Response(422, stream=httpx.ByteStream(json.dumps(payload).encode()), headers={
            "X-Request-ID": correlation, "X-Correlation-ID": supplied_secret,
        })

    hook_calls = []
    def hook(response):
        hook_calls.append(response.status_code)
        with pytest.raises(httpx.ResponseNotRead):
            response.json()

    with httpx.Client(transport=httpx.MockTransport(reply), event_hooks={"response": [hook]}) as client:
        with pytest.raises(HePaidHTTPError) as caught:
            HePaid(supplied_secret, client=client).call("POST", "/virtual-accounts", key="fixture")

    assert hook_calls == [422]
    error = caught.value
    assert error.status_code == 422
    assert error.response_body == {
        "code": "validation_failed", "validation_fields": ["customer.email", "identity.number"],
    }
    assert error.correlation_ids == {"x-request-id": correlation}
    assert correlation in caplog.text
    assert "validation_failed" in caplog.text
    assert private not in caplog.text and supplied_secret not in caplog.text
    assert str(error) == "HePaid request failed"


@pytest.mark.parametrize("body", [b"<html>private fixture</html>", b'{"error":{"code":"hp_test_sk_private"}}'])
def test_hepaid_error_omits_unrecognized_or_unstructured_body(body, caplog):
    transport = httpx.MockTransport(lambda _: httpx.Response(422, content=body))
    with httpx.Client(transport=transport) as client, pytest.raises(HePaidHTTPError) as caught:
        HePaid("hp_test_sk_fixture", client=client).call("GET", "/product")
    assert caught.value.response_body == {"code": None, "validation_fields": []}
    assert "private" not in caplog.text
