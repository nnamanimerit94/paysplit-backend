import base64
import hashlib
import io
import json
from types import SimpleNamespace

import httpx
import pytest

from scripts import check_password_recovery as recovery


def invoke_callback(path, host="127.0.0.1:8765", existing=None):
    handler = recovery.Callback.__new__(recovery.Callback)
    handler.path = path
    handler.headers = {"Host": host}
    handler.server = SimpleNamespace(code=existing)
    handler.request_version = "HTTP/1.1"
    handler.requestline = f"GET {path} HTTP/1.1"
    handler.wfile = io.BytesIO()
    handler.do_GET()
    return handler.server.code, handler.wfile.getvalue()


def test_recovery_callback_accepts_one_code_without_echo():
    secret = "temporary-callback-code"
    code, reply = invoke_callback(f"/auth/callback?code={secret}")
    assert code == secret
    assert b"200 OK" in reply
    assert b"Cache-Control: no-store" in reply
    assert b"Referrer-Policy: no-referrer" in reply
    assert secret.encode() not in reply
    code, reply = invoke_callback("/auth/callback?code=replacement", existing=secret)
    assert code == secret
    assert b"409 Conflict" in reply


@pytest.mark.parametrize(("path", "host", "status"), [
    ("/auth/callback?code=one", "example.test", b"404"),
    ("/elsewhere?code=one", "127.0.0.1:8765", b"404"),
    ("http://example.test/auth/callback?code=one", "127.0.0.1:8765", b"404"),
    ("/auth/callback?code=one&code=", "127.0.0.1:8765", b"400"),
])
def test_recovery_rejects_unexpected_callback(path, host, status):
    code, reply = invoke_callback(path, host)
    assert code is None
    assert reply.split()[1] == status
    assert b"code=one" not in reply


def test_recovery_provider_error_is_sanitized_and_does_not_capture_code():
    code, reply = invoke_callback(
        "/auth/callback?error=access_denied&error_code=otp_expired"
        "&error_description=private-fixture-detail&code=unexpected-fixture-code"
    )
    assert code is None
    assert b"400 Bad Request" in reply
    assert b"Supabase rejected the recovery link as invalid or expired." in reply
    assert b"private-fixture-detail" not in reply
    assert b"unexpected-fixture-code" not in reply


@pytest.mark.parametrize("verify_previous", [False, True])
def test_configured_recovery_uses_pkce_and_does_not_print_secrets(monkeypatch, capsys, verify_previous):
    email = "recovery@example.test"
    password = "fixture-password"
    previous_password = "previous-fixture-password"
    verifier = "fixture-pkce-verifier"
    callback_code = "fixture-callback-code"
    recovery_token = "fixture-recovery-token"
    sign_in_token = "fixture-sign-in-token"
    publishable_key = "fixture-publishable-key"
    requests = []
    monkeypatch.setattr(recovery, "dotenv_values", lambda *_args, **_kwargs: {
        "SUPABASE_URL": "https://fixture.supabase.co",
        "SUPABASE_PUBLISHABLE_KEY": publishable_key,
        "PAYSPLIT_RECOVERY_TEST_EMAIL": email,
        "PAYSPLIT_RECOVERY_TEST_NEW_PASSWORD": password,
        "PAYSPLIT_RECOVERY_TEST_PREVIOUS_PASSWORD": previous_password,
    })
    monkeypatch.setattr(recovery.secrets, "token_urlsafe", lambda _size: verifier)
    monkeypatch.setattr(recovery, "read_private", lambda _prompt: pytest.fail("unexpected prompt"))

    class FixtureListener:
        code = None

        def __init__(self, address, handler):
            assert address == ("127.0.0.1", 8765)
            assert handler is recovery.Callback

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def handle_request(self):
            self.code = callback_code

    def reply(request):
        payload = json.loads(request.content) if request.content else {}
        requests.append((request.method, request.url.path, request.url.params.get("grant_type")))
        user = {"id": "user-fixture", "email": email}
        if request.url.path == "/auth/v1/recover":
            assert request.headers["apikey"] == publishable_key
            assert request.url.params["redirect_to"] == recovery.REDIRECT_URL
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
            assert payload == {"email": email, "code_challenge": challenge.decode(), "code_challenge_method": "s256"}
            return httpx.Response(200, json={})
        if request.url.params.get("grant_type") == "pkce":
            assert payload == {"auth_code": callback_code, "code_verifier": verifier}
            return httpx.Response(200, json={"access_token": recovery_token, "user": user})
        if request.url.path == "/auth/v1/user":
            assert request.headers["Authorization"] == f"Bearer {recovery_token}"
            assert payload == {"password": password}
            return httpx.Response(200, json=user)
        if request.url.params.get("grant_type") == "password":
            if payload.get("password") == previous_password:
                assert verify_previous and payload["email"] == email
                if len(requests) == 1:
                    return httpx.Response(200, json={"user": user})
                return httpx.Response(400, json={"error_code": "invalid_credentials"})
            assert payload == {"email": email, "password": password}
            return httpx.Response(200, json={"access_token": sign_in_token, "user": user})
        assert str(request.url) == recovery.HOSTED_IDENTITY
        assert request.headers["Authorization"] == f"Bearer {sign_in_token}"
        assert "apikey" not in request.headers
        return httpx.Response(200, json={})

    client = httpx.Client
    monkeypatch.setattr(recovery, "RecoveryListener", FixtureListener)
    monkeypatch.setattr(recovery.httpx, "Client", lambda **kwargs: client(
        transport=httpx.MockTransport(reply), **kwargs,
    ))
    recovery.run(True, use_configured_test_user=True, verify_previous_password=verify_previous)
    expected = [
        ("POST", "/auth/v1/recover", None),
        ("POST", "/auth/v1/token", "pkce"),
        ("PUT", "/auth/v1/user", None),
        ("POST", "/auth/v1/token", "password"),
        ("GET", "/api/v1/me", None),
    ]
    if verify_previous:
        expected.insert(0, ("POST", "/auth/v1/token", "password"))
        expected.insert(-1, ("POST", "/auth/v1/token", "password"))
    assert requests == expected
    output = capsys.readouterr().out
    if verify_previous:
        assert "Sign in with previous password before recovery: HTTP 200" in output
        assert "Sign in with previous password after recovery: HTTP 400" in output
    for value in (email, password, previous_password, verifier, callback_code, recovery_token, sign_in_token, publishable_key):
        assert value not in output
