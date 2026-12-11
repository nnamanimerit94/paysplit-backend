import httpx
import pytest

from app.hepaid import TEST_BASE_URL, verify_test_product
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
    from app.hepaid import HePaid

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
