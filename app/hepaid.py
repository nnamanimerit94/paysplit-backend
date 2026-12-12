"""Credential-safe preflight for the assessment's HePaid test product."""
import argparse
import hmac
import logging
import time
from uuid import uuid4
import os
import re

import httpx
from dotenv import load_dotenv

from app.providers import ProviderError, VirtualAccount, _integer, _object, _request, _require, _text

TEST_BASE_URL = "https://hepaid-be-dev-14573850302.europe-west1.run.app/v1"
logger = logging.getLogger(__name__)
_ERROR_CODES = {
    "unauthorized", "secret_key_required", "validation_failed", "idempotency_key_required",
    "idempotency_in_progress", "duplicate_reference", "idempotency_key_reused", "product_disabled",
    "virtual_accounts_not_available_for_split", "no_gateway_available", "identity_required",
    "gateway_refused", "rate_limited", "internal_error", "not_found", "insufficient_balance",
}
_VALIDATION_FIELD = re.compile(
    r"(?:reference|accountName|currency|preferredBanks(?:\[\d{1,2}\])?|metadata|amount|narration|"
    r"customer(?:\.(?:email|name|externalId))?|identity(?:\.(?:number|type))?|"
    r"identities(?:\[\d{1,2}\](?:\.(?:number|type))?)?)",
)
_CORRELATION_VALUE = re.compile(r"(?:[a-fA-F0-9]{32}|[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})")


class HePaidHTTPError(ProviderError):
    def __init__(self, response: httpx.Response):
        super().__init__("HePaid request failed", response.status_code)
        payload = None
        if len(response.content) <= 16_384:
            try:
                payload = response.json()
            except (ValueError, RecursionError):
                pass
        error = payload.get("error") if isinstance(payload, dict) else None
        error = error if isinstance(error, dict) else {}
        code = error.get("code")
        details = error.get("details")
        fields = (
            sorted(field for field in details if _VALIDATION_FIELD.fullmatch(field))
            if isinstance(details, dict) else []
        )
        self.response_body = {
            "code": code if isinstance(code, str) and code in _ERROR_CODES else None,
            "validation_fields": fields,
        }
        self.correlation_ids = {}
        for name in ("x-request-id", "x-correlation-id", "x-trace-id", "x-cloud-trace-context"):
            value = response.headers.get(name, "")
            if name == "x-cloud-trace-context":
                value = value.split("/", 1)[0]
            if _CORRELATION_VALUE.fullmatch(value):
                self.correlation_ids[name] = value
        logger.warning(
            "HePaid HTTP failure status=%s body=%s correlation_ids=%s",
            self.status_code, self.response_body, self.correlation_ids,
        )


def verify_test_product(secret: str, *, client: httpx.Client | None = None) -> None:
    if not re.fullmatch(r"hp_test_sk_[A-Za-z0-9_-]+", secret):
        raise ProviderError("HePaid test secret required")
    payload = _request(client, "GET", f"{TEST_BASE_URL}/product",
                       headers={"Authorization": f"Bearer {secret}"}, http_error=HePaidHTTPError)
    if payload.get("success") is not True:
        raise ProviderError("HePaid rejected the product check")
    product = _object(payload.get("data"))
    if product.get("mode") != "Test" or product.get("keyKind") != "Secret":
        raise ProviderError("HePaid did not confirm a test secret")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    load_dotenv()
    try:
        verify_test_product(os.getenv("HEPAID_SECRET_KEY", ""))
    except ProviderError as error:
        suffix = f" (HTTP {error.status_code})" if error.status_code else ""
        parser.exit(2, f"{error}{suffix}\n")
    print("HePaid accepted a test-mode secret.")


if __name__ == "__main__":
    main()


class HePaid:
    def __init__(self, secret: str, *, webhook_secret: str = "", client: httpx.Client | None = None):
        if not re.fullmatch(r"hp_test_sk_[A-Za-z0-9_-]+", secret):
            raise ProviderError("HePaid test secret required")
        self.secret = secret
        self.webhook_secret = webhook_secret
        self.client = client

    def call(self, method, path, *, key=None, **kwargs):
        headers = {"Authorization": f"Bearer {self.secret}"}
        if method == "POST":
            if not key:
                raise ProviderError("HePaid write requires an idempotency key")
            headers["Idempotency-Key"] = key
        payload = _request(self.client, method, TEST_BASE_URL + path, headers=headers,
                           http_error=HePaidHTTPError, **kwargs)
        if payload.get("success") is not True:
            raise ProviderError("HePaid operation rejected")
        return payload.get("data")

    @staticmethod
    def reference(value):
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", value):
            raise ProviderError("Invalid HePaid reference")
        return value

    @staticmethod
    def _customer(external_id, email, name):
        return {"externalId": external_id, "email": email, "name": name}

    def create_collection_account(self, *, reference, customer_external_id, customer_email, customer_name,
                                  idempotency_key, identity=None):
        data = {"reference": self.reference(reference), "currency": "NGN", "preferredBanks": ["035"],
                "customer": self._customer(customer_external_id, customer_email, customer_name)}
        if identity:
            data["identity"] = {"type": identity[0], "number": identity[1]}
        row = _object(self.call("POST", "/virtual-accounts", key=idempotency_key, json=data))
        return self._collection_account(row, reference, customer_external_id, customer_email)

    def verify_collection_account(self, reference, customer_external_id, customer_email):
        row = _object(self.call("GET", f"/virtual-accounts/{self.reference(reference)}"))
        return self._collection_account(row, reference, customer_external_id, customer_email)

    @staticmethod
    def _collection_account(row, reference, customer_external_id, customer_email):
        customer = _object(row.get("customer"))
        accounts = row.get("accounts")
        _require(row.get("reference") == reference and row.get("mode") == "Test"
                 and row.get("status") == "Active" and row.get("currency") == "NGN"
                 and customer.get("externalId", customer_external_id) == customer_external_id
                 and customer.get("email") == customer_email and isinstance(accounts, list))
        selected = [_object(item) for item in accounts if _object(item).get("bankCode") == "035"]
        _require(len(selected) == 1)
        bank = selected[0]
        # The published customer DTO omits its ID. Persist a stable email binding in that case.
        return VirtualAccount(_text(row, "id"), customer.get("id") or customer_email,
                              _text(bank, "accountNumber", r"[0-9]{10}"),
                              _text(bank, "accountName"), _text(bank, "bankName"))

    def verified_transaction(self, reference):
        row = _object(self.call("POST", f"/transactions/{self.reference(reference)}/verify", key=uuid4().hex))
        _require(row.get("reference") == reference and row.get("mode") == "Test"
                 and row.get("currency") == "NGN" and row.get("source") == "VirtualAccount")
        return row

    def available_ngn(self):
        rows = self.call("GET", "/balances")
        _require(isinstance(rows, list))
        matches = [_object(row) for row in rows if _object(row).get("currency") == "NGN"]
        _require(len(matches) == 1 and matches[0].get("mode") == "Test")
        return _integer(matches[0], "available")

    def resolve_name(self, bank_code, account_number):
        row = _object(self.call("GET", "/banks/resolve", params={"bankCode": bank_code, "accountNumber": account_number}))
        return _text(row, "accountName")

    def send_transfer(self, reference, amount, bank_code, account_number, account_name):
        return self.call("POST", "/transfers", key=reference, json={
            "reference": reference, "amount": amount, "currency": "NGN", "narration": "PaySplit salary split",
            "recipient": {"bankCode": bank_code, "accountNumber": account_number, "accountName": account_name},
        })

    def get_transfer(self, reference):
        row = _object(self.call("GET", f"/transfers/{self.reference(reference)}"))
        _require(row.get("reference") == reference and row.get("mode") == "Test"
                 and row.get("currency") == "NGN" and row.get("sourceWallet") is None)
        return row

    def credit_wallet(self, wallet, reference, amount):
        return self.call("POST", f"/wallets/{self.reference(wallet)}/credits", key=reference, json={
            "reference": reference, "amount": amount, "currency": "NGN", "narration": "PaySplit savings",
        })

    def create_savings_wallet(self, reference, user_id, email, identity):
        body = {"reference": self.reference(reference), "currency": "NGN", "preferredBanks": ["035"],
                "customer": self._customer(user_id, email, "PaySplit Sandbox")}
        if identity:
            body["identity"] = {"type": identity[0], "number": identity[1]}
        row = _object(self.call("POST", "/wallets", key=reference, json=body))
        _require(row.get("reference") == reference and row.get("mode") == "Test"
                 and row.get("status") == "Active" and row.get("currency") == "NGN"
                 and _object(row.get("customer")).get("email") == email)
        return reference

    def get_wallet_credit(self, reference):
        row = _object(self.call("GET", f"/wallet-credits/{self.reference(reference)}"))
        _require(row.get("reference") == reference and row.get("currency") == "NGN" and row.get("sourceWallet") is None)
        return row

    def verify_webhook(self, body, headers, *, now=None):
        if not self.webhook_secret.startswith("whsec_"):
            return False
        pairs = headers.get("HePaid-Signature", "").split(",")
        fields = dict(part.strip().split("=", 1) for part in pairs if "=" in part)
        timestamp, signature = fields.get("t", ""), fields.get("v1", "")
        if len(pairs) != 2 or not re.fullmatch(r"[0-9]{1,12}", timestamp) or not re.fullmatch(r"[0-9a-f]{64}", signature):
            return False
        if abs((time.time() if now is None else now) - int(timestamp)) > 300:
            return False
        expected = hmac.digest(self.webhook_secret.encode(), timestamp.encode() + b"." + body, "sha256").hex()
        return hmac.compare_digest(expected, signature)
