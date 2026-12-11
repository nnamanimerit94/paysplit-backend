"""Verify the Flutterwave v4 signature against the original request body."""

import base64
import hmac
import re

from app.providers import _header


def verify_webhook(body, headers, secret):
    signature = _header(headers, "flutterwave-signature")
    if not secret or not re.fullmatch(r"[A-Za-z0-9+/]{43}=", signature):
        return False
    expected = base64.b64encode(hmac.digest(secret.encode(), body, "sha256")).decode("ascii")
    return hmac.compare_digest(expected, signature)
