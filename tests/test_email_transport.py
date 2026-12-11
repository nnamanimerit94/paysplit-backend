import smtplib

import pytest

from app.email_transport import ZeptoMailSMTP
from app.providers import ProviderError

HOST = "smtp.fixture.example"
SENDER = "notices@example.test"
RECIPIENT = "candidate@example.test"
KEY = "fixture-notification-reference"


@pytest.fixture
def relay(monkeypatch):
    class FakeRelay:
        def __init__(self):
            self.calls = []
            self.message = None
            self.refused = {}
            self.send_error = None
            self.tls_error = None

        def connect(self, host, port, *, timeout, context=None):
            assert host == HOST
            assert timeout == 8
            self.calls.append(f"connect:{port}")
            if port == 465:
                assert context.check_hostname
            return self

        def starttls(self, *, context):
            self.calls.append("starttls")
            assert context.check_hostname
            if self.tls_error:
                raise self.tls_error

        def login(self, username, password):
            assert (username, password) == ("fixture-user", "fixture-password")
            self.calls.append("login")

        def send_message(self, message, *, from_addr, to_addrs):
            assert (from_addr, to_addrs) == (SENDER, [RECIPIENT])
            self.calls.append("send")
            self.message = message
            if self.send_error:
                raise self.send_error
            return self.refused

        def close(self):
            self.calls.append("close")

    fake = FakeRelay()
    monkeypatch.setattr("app.email_transport.smtplib.SMTP", fake.connect)
    monkeypatch.setattr("app.email_transport.smtplib.SMTP_SSL", fake.connect)
    return fake


def _send(port=587, *, key=KEY, recipient=RECIPIENT):
    adapter = ZeptoMailSMTP(HOST, port, "fixture-user", "fixture-password", SENDER)
    return adapter.send_email(recipient, "PaySplit update", "Synthetic test notification", key)


@pytest.mark.parametrize("port, expected_calls", [
    (587, ["connect:587", "starttls", "login", "send", "close"]),
    (465, ["connect:465", "login", "send", "close"]),
])
def test_smtp_tls_and_stable_trace(relay, port, expected_calls):
    first = _send(port)
    message = relay.message
    assert relay.calls == expected_calls
    assert str(message["X-TM-Idempotency-Key"]) == KEY
    assert first == f"zeptomail-smtp:{message['X-TM-Client-Ref']}"
    assert str(message["Message-ID"]) == f"<{message['X-TM-Client-Ref']}@example.test>"
    assert _send(port) == first
    assert str(relay.message["Message-ID"]) == str(message["Message-ID"])


def test_starttls_failure_prevents_login_or_send(relay):
    relay.tls_error = smtplib.SMTPNotSupportedError("TLS unavailable at private fixture endpoint")
    with pytest.raises(ProviderError, match="submission failed") as error:
        _send()
    assert "private fixture" not in str(error.value)
    assert relay.calls == ["connect:587", "starttls", "close"]


def test_relay_failure_is_not_treated_as_accepted_delivery(relay):
    relay.send_error = smtplib.SMTPDataError(554, b"duplicate attempt internal relay detail")
    with pytest.raises(ProviderError, match="submission failed") as error:
        _send()
    assert error.value.status_code == 554
    assert "internal relay detail" not in str(error.value)
    assert relay.calls[-1] == "close"


def test_refused_recipient_is_not_treated_as_accepted_delivery(relay):
    relay.refused = {RECIPIENT: (550, b"mailbox unavailable")}
    with pytest.raises(ProviderError, match="recipient refused") as error:
        _send()
    assert RECIPIENT not in str(error.value)


@pytest.mark.parametrize("override", [
    {"host": "https://smtp.fixture.example"},
    {"host": "smtp.fixture.example:587"},
    {"port": 25},
    {"sender": "invalid-sender"},
])
def test_invalid_configuration_does_not_connect(relay, override):
    settings = {
        "host": HOST, "port": 587, "username": "fixture-user",
        "password": "fixture-password", "sender": SENDER,
    }
    with pytest.raises(ProviderError):
        ZeptoMailSMTP(**(settings | override))
    assert relay.calls == []


@pytest.mark.parametrize("kwargs", [
    {"key": "abcdefghij" * 10 + "k"},
    {"key": "retry\r\nBcc: other@example.test"},
    {"recipient": "recipient@example.test\r\nBcc: other@example.test"},
])
def test_invalid_message_rejected_before_connecting(relay, kwargs):
    with pytest.raises(ProviderError):
        _send(**kwargs)
    assert relay.calls == []
