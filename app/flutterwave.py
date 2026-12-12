"""Flutterwave v4 sandbox evidence reads and raw-body signature validation."""

from decimal import Decimal
import re
from time import monotonic

from app.providers import ProviderError, _integer, _object, _request, _require, _text

TOKEN_URL = "https://idp.flutterwave.com/realms/flutterwave/protocol/openid-connect/token"
SANDBOX_API = "https://developersandbox-api.flutterwave.com"


def ngn_to_kobo(value):
    if type(value) not in (int, Decimal):
        raise ProviderError("Invalid Flutterwave amount")
    amount = Decimal(value)
    if not amount.is_finite() or amount < 0 or amount >= Decimal("92233720368547758.08"):
        raise ProviderError("Invalid Flutterwave amount")
    if 0 < amount < Decimal("0.01"):
        raise ProviderError("Invalid fractional kobo in Flutterwave amount")
    numerator, denominator = amount.as_integer_ratio()
    kobo, remainder = divmod(numerator * 100, denominator)
    if remainder:
        raise ProviderError("Invalid fractional kobo in Flutterwave amount")
    return kobo


class FlutterwaveSandbox:
    def __init__(self, client_id, client_secret, *, client=None):
        if not client_id or not client_secret:
            raise ProviderError("Flutterwave sandbox credentials required")
        self._client_id = client_id
        self._client_secret = client_secret
        self._client = client
        self._token = ""
        self._expires_at = 0.0

    def _access_token(self):
        if monotonic() >= self._expires_at:
            requested_at = monotonic()
            payload = _request(self._client, "POST", TOKEN_URL, data={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            })
            token = _text(payload, "access_token", r"[A-Za-z0-9._~-]+")
            ttl = _integer(payload, "expires_in", 1)
            self._token = token
            self._expires_at = requested_at + max(0, min(ttl, 3600) - 15)
        return self._token

    def _call(self, method, path, *, key=None, **kwargs):
        if method == "POST" and not key:
            raise ProviderError("Flutterwave sandbox write requires an idempotency key")
        headers = {"Authorization": f"Bearer {self._access_token()}"}
        if key is not None:
            headers["X-Idempotency-Key"] = key
        payload = _request(
            self._client, method, SANDBOX_API + path, parse_float=Decimal, headers=headers, **kwargs,
        )
        _require(payload.get("status") == "success")
        return payload.get("data")

    def list_customers(self):
        rows = self._call("GET", "/customers", params={"page": 1})
        _require(isinstance(rows, list))
        return rows

    def available_ngn(self):
        balance = _object(self._call("GET", "/wallets/balances/NGN"))
        _require(balance.get("currency") == "NGN")
        return ngn_to_kobo(balance.get("available_balance"))

    def read_charge(self, charge_id):
        if not re.fullmatch(r"chg_[A-Za-z0-9_-]{1,100}", charge_id):
            raise ProviderError("Invalid Flutterwave charge ID")
        charge = _object(self._call("GET", f"/charges/{charge_id}"))
        _require(charge.get("id") == charge_id)
        return charge

    def read_static_account(self, account_id):
        if not re.fullmatch(r"van_[A-Za-z0-9_-]{1,100}", account_id):
            raise ProviderError("Invalid Flutterwave virtual account ID")
        account = _object(self._call("GET", f"/virtual-accounts/{account_id}"))
        _require(account.get("id") == account_id and account.get("account_type") == "static"
                 and account.get("currency") == "NGN" and account.get("status") == "active")
        return account

    def list_account_charges(self, account_id):
        if not re.fullmatch(r"van_[A-Za-z0-9_-]{1,100}", account_id):
            raise ProviderError("Invalid Flutterwave virtual account ID")
        rows = self._call("GET", "/charges", params={"virtual_account_id": account_id, "page": 1})
        _require(isinstance(rows, list))
        return rows

    def create_customer(self, email, first_name, last_name, *, key):
        row = _object(self._call("POST", "/customers", key=key, json={
            "email": email, "name": {"first": first_name, "last": last_name},
        }))
        _require(row.get("email") == email)
        return _text(row, "id", r"cus_[A-Za-z0-9_-]{1,100}")

    def create_static_account(self, customer_id, reference, identity_kind, identity_value, *, key):
        if identity_kind not in {"bvn", "nin"} or not re.fullmatch(r"[0-9]{11}", identity_value):
            raise ProviderError("Flutterwave sandbox identity fixture required")
        row = _object(self._call("POST", "/virtual-accounts", key=key, json={
            "reference": reference, "customer_id": customer_id, "amount": 0,
            "currency": "NGN", "bank_code": "090567", "account_type": "static",
            "narration": "PaySplit Sandbox", identity_kind: identity_value,
        }))
        _require(row.get("reference") == reference and row.get("customer_id") == customer_id
                 and row.get("account_type") == "static" and row.get("currency") == "NGN"
                 and row.get("status") == "active")
        _text(row, "account_number", r"[0-9]{10}")
        return _text(row, "id", r"van_[A-Za-z0-9_-]{1,100}")
