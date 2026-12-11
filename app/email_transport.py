"""Optional ZeptoMail SMTP delivery for the notification outbox."""

import hashlib
import re
import smtplib
import ssl
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate

from app.providers import ProviderError

HOSTNAME = re.compile(
    r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",
    re.IGNORECASE | re.ASCII,
)


def _parse_address(value: str) -> Address:
    address = Address(addr_spec=value)
    if not address.username or not HOSTNAME.fullmatch(address.domain):
        raise ValueError("Invalid email address")
    return address


class ZeptoMailSMTP:
    def __init__(self, host: str, port: int, username: str, password: str, sender: str):
        if not HOSTNAME.fullmatch(host) or port not in (465, 587) or not username or not password:
            raise ProviderError("Invalid ZeptoMail SMTP configuration")
        try:
            self._sender = _parse_address(sender)
        except (ValueError, MessageError):
            raise ProviderError("Invalid ZeptoMail SMTP sender") from None
        self._host = host
        self._port = port
        self._username = username
        self._password = password

    def send_email(self, recipient: str, subject: str, text: str, idempotency_key: str) -> str:
        if not re.fullmatch(r"[!-~]{1,100}", idempotency_key):
            raise ProviderError("Invalid ZeptoMail SMTP idempotency key")

        trace = hashlib.sha256(idempotency_key.encode("ascii")).hexdigest()
        message = EmailMessage()
        try:
            address = _parse_address(recipient)
            message["From"] = self._sender
            message["To"] = address
            message["Subject"] = subject
            message["Date"] = formatdate(usegmt=True)
            message["Message-ID"] = f"<{trace}@{self._sender.domain}>"
            message["X-TM-Idempotency-Key"] = idempotency_key
            message["X-TM-Client-Ref"] = trace
            message.set_content(text)
        except (ValueError, MessageError):
            raise ProviderError("Invalid ZeptoMail SMTP message") from None

        try:
            context = ssl.create_default_context()
            if self._port == 465:
                relay = smtplib.SMTP_SSL(self._host, self._port, timeout=8, context=context)
            else:
                relay = smtplib.SMTP(self._host, self._port, timeout=8)
            try:
                if self._port == 587:
                    relay.starttls(context=context)
                relay.login(self._username, self._password)
                refused = relay.send_message(
                    message, from_addr=self._sender.addr_spec, to_addrs=[address.addr_spec],
                )
            finally:
                relay.close()
        except OSError as error:
            status = error.smtp_code if isinstance(error, smtplib.SMTPResponseException) else None
            raise ProviderError("ZeptoMail SMTP submission failed", status) from None

        if refused:
            raise ProviderError("ZeptoMail SMTP recipient refused")
        # SMTP acceptance is tracked by local correlation ID. This is not an inbox receipt.
        return f"zeptomail-smtp:{trace}"
