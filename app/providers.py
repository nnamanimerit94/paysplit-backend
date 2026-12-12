"""Outbound sandbox adapters. Database state transitions belong to the caller."""

import hmac
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx


class ProviderError(RuntimeError):
    """A sanitized provider failure. A failed request can have an unknown outcome."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class VirtualAccount:
    id: str
    customer_code: str
    account_number: str
    account_name: str
    bank_name: str


@dataclass(frozen=True)
class Deposit:
    reference: str
    amount: int
    fees: int
    account_number: str
    customer_code: str
    paid_at: datetime
    transaction_id: int


@dataclass(frozen=True)
class Refund:
    reference: str
    amount: int
    refunded_at: datetime


@dataclass(frozen=True)
class Transfer:
    reference: str
    amount: int
    recipient_code: str
    status: str
    fees: int | None


@dataclass(frozen=True)
class Verification:
    reference: str
    status: str


def _request(
    client: httpx.Client | None, method: str, url: str, *, parse_float=None, http_error=None, **kwargs: Any
) -> dict[str, Any]:
    try:
        if client is None:
            with httpx.Client(timeout=8, trust_env=False) as owned_client:
                response = owned_client.request(method, url, **kwargs)
        else:
            response = client.request(method, url, timeout=8, follow_redirects=False, **kwargs)
    except httpx.RequestError:
        raise ProviderError("Provider connection failed") from None
    if not response.is_success:
        if http_error is not None:
            raise http_error(response)
        raise ProviderError("Provider request failed", response.status_code)
    try:
        payload = response.json() if parse_float is None else response.json(parse_float=parse_float)
    except ValueError:
        raise ProviderError("Invalid provider response") from None
    return _object(payload)


def _object(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ProviderError("Invalid provider response")
    return value


def _text(data: dict[str, Any], key: str, pattern: str | None = None) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value or (pattern and not re.fullmatch(pattern, value)):
        raise ProviderError("Invalid provider response field")
    return value


def _integer(data: dict[str, Any], key: str, minimum: int = 0) -> int:
    value = data.get(key)
    if type(value) is not int or not minimum <= value <= 2**63 - 1:
        raise ProviderError("Invalid provider amount or identifier")
    return value


def _require(condition: bool) -> None:
    if not condition:
        raise ProviderError("Provider response does not match the expected operation")


def _header(headers: Mapping[str, str], name: str) -> str:
    return next((value for key, value in headers.items() if key.lower() == name), "")


def _mac_matches(secret: str, body: bytes, signature: str, algorithm: str) -> bool:
    length = 128 if algorithm == "sha512" else 64
    return bool(
        secret
        and re.fullmatch(rf"[0-9a-f]{{{length}}}", signature)
        and hmac.compare_digest(hmac.digest(secret.encode(), body, algorithm).hex(), signature)
    )


class Paystack:
    """Use the shared Paystack endpoint with test credentials only."""

    def __init__(
        self,
        secret_key: str,
        *,
        webhook_secret: str = "",
        client: httpx.Client | None = None,
    ):
        if not re.fullmatch(r"sk_test_[a-zA-Z0-9]+", secret_key):
            raise ProviderError("Paystack test credentials are required")
        if webhook_secret and not webhook_secret.startswith("whsec_"):
            raise ProviderError("Invalid Paystack webhook secret")
        self._key = secret_key
        self._webhook_secret = webhook_secret
        self._client = client

    def _call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        payload = _request(
            self._client,
            method,
            "https://api.paystack.co" + path,
            headers={"Authorization": f"Bearer {self._key}"},
            **kwargs,
        )
        _require(payload.get("status") is True)
        return _object(payload.get("data"))

    def create_customer(self, email: str, first_name: str, last_name: str, phone: str) -> str:
        data = self._call(
            "POST", "/customer",
            json={"email": email, "first_name": first_name, "last_name": last_name, "phone": phone},
        )
        _require(data.get("domain", "test") == "test" and data.get("email") == email)
        return _text(data, "customer_code", r"CUS_[A-Za-z0-9]+")

    def create_collection_account(self, customer_code: str) -> VirtualAccount:
        if not re.fullmatch(r"CUS_[A-Za-z0-9]+", customer_code):
            raise ProviderError("Invalid Paystack customer code")
        data = self._call(
            "POST", "/dedicated_account", json={"customer": customer_code, "preferred_bank": "test-bank"}
        )
        return self._collection_account(data, customer_code)

    def verify_collection_account(self, account_id: str, customer_code: str) -> VirtualAccount:
        if not re.fullmatch(r"[1-9][0-9]{0,19}", account_id):
            raise ProviderError("Invalid Paystack virtual account ID")
        data = self._call("GET", f"/dedicated_account/{account_id}")
        account = self._collection_account(data, customer_code)
        _require(account.id == account_id)
        return account

    @staticmethod
    def _collection_account(data: dict, customer_code: str) -> VirtualAccount:
        customer = _object(data.get("customer"))
        bank = _object(data.get("bank"))
        _require(
            data.get("active") is True
            and data.get("assigned") is True
            and data.get("currency") == "NGN"
            and bank.get("slug") == "test-bank"
            and customer.get("customer_code") == customer_code
        )
        return VirtualAccount(
            str(_integer(data, "id", 1)), customer_code, _text(data, "account_number", r"[0-9]{10}"),
            _text(data, "account_name"), _text(bank, "name"),
        )

    def verify_deposit(self, reference: str) -> Deposit:
        return self._read_deposit(reference, {"success"})

    def _read_deposit(self, reference: str, statuses: set[str]) -> Deposit:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.=\-]{0,119}", reference):
            raise ProviderError("Invalid Paystack deposit reference")
        data = self._call("GET", f"/transaction/verify/{reference}")
        authorization = _object(data.get("authorization"))
        _require(
            data.get("domain") == "test"
            and isinstance(data.get("status"), str)
            and data["status"] in statuses
            and data.get("currency") == "NGN"
            and data.get("reference") == reference
            and authorization.get("channel") == "dedicated_nuban"
        )
        try:
            paid_at = datetime.fromisoformat(data.get("paid_at") or _text(data, "paidAt"))
        except (ValueError, TypeError):
            raise ProviderError("Invalid Paystack payment time") from None
        _require(paid_at.utcoffset() is not None)
        amount = _integer(data, "amount", 1)
        fees = _integer(data, "fees")
        _require(fees <= amount)
        transaction_id = data.get("id")
        _require(type(transaction_id) is int and 0 < transaction_id < 2**64)
        return Deposit(
            reference, amount, fees,
            _text(authorization, "receiver_bank_account_number", r"[0-9]{10}"),
            _text(_object(data.get("customer")), "customer_code", r"CUS_[A-Za-z0-9]+"),
            paid_at.astimezone(UTC),
            transaction_id,
        )

    def verify_refunds(self, transaction_reference: str, refund_reference: str | None) -> list[Refund]:
        deposit = self._read_deposit(transaction_reference, {"success", "reversed", "reversal_pending"})
        params = {"transaction": deposit.transaction_id, "currency": "NGN", "perPage": 100}
        if refund_reference is not None:
            params["reference"] = refund_reference
        response = _request(
            self._client, "GET", "https://api.paystack.co/refund",
            headers={"Authorization": f"Bearer {self._key}"}, params=params,
        )
        rows = response.get("data")
        _require(response.get("status") is True and isinstance(rows, list) and len(rows) < 100)
        meta = response.get("meta")
        if meta is not None:
            _require(_object(meta).get("pageCount", 1) == 1)
        refunds = []
        for item in rows:
            row = _object(item)
            _require(
                row.get("domain") == "test" and row.get("currency") == "NGN"
                and type(row.get("transaction")) is int and row["transaction"] == deposit.transaction_id
            )
            if refund_reference is not None:
                _require(row.get("reference") == refund_reference or row.get("refund_reference") == refund_reference)
            if row.get("status") != "processed":
                continue
            try:
                refunded = datetime.fromisoformat(_text(row, "refunded_at"))
            except ValueError:
                raise ProviderError("Invalid Paystack refund time") from None
            amount = _integer(row, "amount", 1)
            _require(refunded.utcoffset() is not None and amount <= deposit.amount)
            refunds.append(Refund(str(_integer(row, "id", 1)), amount, refunded.astimezone(UTC)))
        _require(bool(refunds))
        return refunds

    def deposit_funds_available(self, deposit: Deposit) -> bool:
        """Require a matching credit in the merchant's test payout balance ledger."""
        payload = _request(
            self._client, "GET", "https://api.paystack.co/balance/ledger",
            headers={"Authorization": f"Bearer {self._key}"},
        )
        entries = payload.get("data")
        _require(payload.get("status") is True and isinstance(entries, list))
        net_amount = deposit.amount - deposit.fees
        _require(net_amount > 0)
        matches = []
        for entry in entries:
            row = _object(entry)
            if (
                row.get("domain") == "test" and row.get("currency") == "NGN"
                and row.get("model_responsible") == "Transaction"
                and type(row.get("model_row")) is int
                and row["model_row"] == deposit.transaction_id
            ):
                difference = row.get("difference")
                _require(type(difference) is int)
                matches.append(difference)
        # Missing evidence or a visible debit for the same transaction keeps the pay-in
        # in reconciliation. An unrelated prefunded balance cannot pass this check.
        return matches == [net_amount]

    def create_recipient(self, name: str, account_number: str, bank_code: str) -> str:
        if not re.fullmatch(r"[0-9]{10}", account_number) or not re.fullmatch(r"[0-9]{3,6}", bank_code):
            raise ProviderError("Invalid Nigerian recipient account details")
        data = self._call(
            "POST", "/transferrecipient", json={
                "type": "nuban", "name": name, "account_number": account_number,
                "bank_code": bank_code, "currency": "NGN",
            },
        )
        details = _object(data.get("details"))
        _require(
            data.get("domain") == "test" and data.get("currency") == "NGN"
            and data.get("active") is True and details.get("account_number") == account_number
            and details.get("bank_code") == bank_code
        )
        return _text(data, "recipient_code", r"RCP_[A-Za-z0-9]+")

    def initiate_transfer(self, reference: str, amount: int, recipient_code: str) -> Transfer:
        self._validate_transfer_reference(reference)
        if type(amount) is not int or not 0 < amount <= 2**63 - 1:
            raise ProviderError("Invalid transfer amount")
        if not re.fullmatch(r"RCP_[A-Za-z0-9]+", recipient_code):
            raise ProviderError("Invalid Paystack recipient code")
        data = self._call(
            "POST", "/transfer", json={
                "reference": reference, "source": "balance", "amount": amount,
                "recipient": recipient_code, "currency": "NGN",
            },
        )
        _require(data.get("amount") == amount)
        return self._transfer(data, reference, recipient_code)

    @staticmethod
    def _validate_transfer_reference(reference: str) -> None:
        if not re.fullmatch(r"[a-z0-9_-]{16,50}", reference):
            raise ProviderError("Invalid Paystack transfer reference")

    def verify_transfer(self, reference: str) -> Transfer:
        self._validate_transfer_reference(reference)
        return self._transfer(self._call("GET", f"/transfer/verify/{reference}"), reference)

    @staticmethod
    def _transfer(
        data: dict[str, Any], reference: str, requested_recipient: str | None = None
    ) -> Transfer:
        _require(
            data.get("domain") == "test" and data.get("currency") == "NGN"
            and data.get("reference") == reference and data.get("source") == "balance"
        )
        recipient = data.get("recipient")
        if isinstance(recipient, dict):
            recipient_code = _text(recipient, "recipient_code", r"RCP_[A-Za-z0-9]+")
            _require(requested_recipient is None or recipient_code == requested_recipient)
        elif type(recipient) is int and requested_recipient and recipient > 0:
            # POST can return a numeric recipient ID. Only GET verifies the actual recipient code.
            recipient_code = requested_recipient
        else:
            raise ProviderError("Missing provider recipient")
        fee = _integer(data, "fee_charged") if data.get("fee_charged") is not None else None
        return Transfer(reference, _integer(data, "amount", 1), recipient_code, _text(data, "status"), fee)

    def verify_webhook(
        self, raw_body: bytes, headers: Mapping[str, str], *, now: int | None = None
    ) -> bool:
        signature = _header(headers, "paystack-signature")
        if not self._webhook_secret:
            return not signature and _mac_matches(
                self._key, raw_body, _header(headers, "x-paystack-signature"), "sha512"
            )

        timestamp = None
        candidates = []
        for part in signature.split(","):
            key, separator, value = part.strip().partition("=")
            if not separator:
                continue
            if key == "t":
                if timestamp is not None or not re.fullmatch(r"[0-9]{1,12}", value):
                    return False
                timestamp = int(value)
            elif key == "v1":
                kid, separator, digest = value.partition(":")
                if kid and separator:
                    candidates.append(digest)

        current = int(time.time()) if now is None else now
        if timestamp is None or abs(current - timestamp) > 300:
            return False
        message = str(timestamp).encode("ascii") + b"." + raw_body
        return any(_mac_matches(self._webhook_secret, message, digest, "sha512") for digest in candidates)


class Dojah:
    """EasyOnboard keeps sensitive proof on the provider side."""

    def __init__(
        self,
        app_id: str,
        secret_key: str,
        widget_id: str,
        *,
        public_key: str = "",
        webhook_secret: str = "",
        client: httpx.Client | None = None,
    ):
        if not all((app_id, secret_key, widget_id)):
            raise ProviderError("Dojah sandbox app, key and widget are required")
        self._app_id = app_id
        self._key = secret_key
        self._widget_id = widget_id
        self._public_key = public_key
        self._webhook_secret = webhook_secret
        self._client = client

    def widget_config(self, reference: str) -> dict[str, Any]:
        if not self._public_key or self._public_key == self._key:
            raise ProviderError("Dojah public widget key is required")
        if not re.fullmatch(r"[A-Za-z0-9_-]{10,128}", reference):
            raise ProviderError("Invalid Dojah verification reference")
        return {
            "app_id": self._app_id,
            "p_key": self._public_key,
            "type": "custom",
            "config": {"widget_id": self._widget_id},
            "reference_id": reference,
        }

    def verify_status(self, reference: str) -> Verification:
        result = _request(
            self._client, "GET", "https://sandbox.dojah.io/api/v1/kyc/verification",
            headers={"Authorization": self._key, "AppId": self._app_id},
            params={"reference_id": reference},
        )
        data = _object(result.get("entity", result))
        _require(data.get("reference_id") == reference)
        # A widget identifier may be omitted from the REST result. Bind it via the signed
        # callback when available and always use the locally issued, unguessable reference.
        _require(data.get("widget_id", self._widget_id) == self._widget_id)
        lifecycle = data.get("verification_status")
        if lifecycle in ("Ongoing", "Pending"):
            return Verification(reference, "pending")
        if lifecycle in ("Failed", "Abandoned"):
            return Verification(reference, "failed")
        if lifecycle != "Completed":
            raise ProviderError("Unknown Dojah verification state")
        checks = _object(data.get("data"))
        identity = _object(checks.get("government_data", {}))
        government = _object(identity.get("data", {}))
        selfie = _object(checks.get("selfie", {}))
        verified = (
            data.get("status") is True and identity.get("status") is True
            and selfie.get("status") is True
            and any(
                isinstance(government.get(kind), dict) and bool(government.get(kind))
                and "error" not in government[kind] and government[kind].get("status") is not False
                for kind in ("nin", "bvn")
            )
        )
        return Verification(reference, "verified" if verified else "failed")

    def verify_webhook(self, raw_body: bytes, headers: Mapping[str, str]) -> bool:
        return _mac_matches(self._webhook_secret, raw_body, _header(headers, "x-dojah-signature"), "sha256")


class Resend:
    def __init__(self, api_key: str, sender: str, *, client: httpx.Client | None = None):
        if not api_key or not sender:
            raise ProviderError("Resend key and sender are required")
        self._key = api_key
        self._sender = sender
        self._client = client

    def send_email(self, recipient: str, subject: str, text: str, idempotency_key: str) -> str:
        if not re.fullmatch(r"[!-~]{1,256}", idempotency_key):
            raise ProviderError("Invalid Resend idempotency key")
        response = _request(
            self._client, "POST", "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {self._key}", "Idempotency-Key": idempotency_key},
            json={"from": self._sender, "to": [recipient], "subject": subject, "text": text},
        )
        return _text(response, "id")
