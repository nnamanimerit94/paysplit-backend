import httpx
import pytest

from app.prembly import Prembly
from app.providers import ProviderError


def verify_fixture(liveness=99.0, face=True):
    calls = []

    def reply(request):
        calls.append(request.url.path)
        assert request.headers["X-API-Key"] == "test_sk_fixture"
        live = request.url.path.endswith("/liveliness_check/")
        return httpx.Response(200, json={
            "status": True, "response_code": "00",
            "verification": {"status": "VERIFIED", "reference": "live" if live else "identity"},
            "data": {"confidence_in_percentage": liveness} if live else {
                "face_data": {"status": face, "response_code": "00" if face else "01"},
            },
        })

    return httpx.MockTransport(reply), calls


def test_prembly_requires_both_liveness_and_face_bound_identity():
    transport, calls = verify_fixture()
    with httpx.Client(transport=transport) as client:
        assert Prembly("test_sk_fixture", client=client).verify("bvn", "00000000000") == ("identity", "live")
    assert len(calls) == 2


@pytest.mark.parametrize(("liveness", "face", "calls_expected"), [(89, True, 1), (99, False, 2)])
def test_prembly_never_accepts_partial_or_insufficient_evidence(liveness, face, calls_expected):
    transport, calls = verify_fixture(liveness, face)
    with httpx.Client(transport=transport) as client:
        with pytest.raises(ProviderError):
            Prembly("test_sk_fixture", client=client).verify("bvn", "00000000000")
    assert len(calls) == calls_expected


def test_prembly_refuses_live_key():
    with pytest.raises(ProviderError, match="test secret required"):
        Prembly("live_sk_fixture")
