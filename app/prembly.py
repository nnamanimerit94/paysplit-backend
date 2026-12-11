"""Explicitly allowlisted, fixture-only Nigerian KYC sandbox integration."""
import os
import re
from uuid import uuid4

from sqlalchemy import select

from app.finance import FinanceError, rearm_auto_cycles
from app.models import Job, KycCheck, User
from app.providers import ProviderError, _object, _request, _require

BASE = "https://api.prembly.com/api/v1/verification/api"
# Public provider-published non-biometric test string for the sandbox API.
IMAGE_FIXTURE = "/9j/4AAQSkZJRgABAQEBLAEsAAD/4QBWRXhpZgAATU0AKg=="


class Prembly:
    def __init__(self, key, *, client=None):
        if not re.fullmatch(r"test_sk_[A-Za-z0-9_-]+", key):
            raise ProviderError("Prembly test secret required")
        self.key = key
        self.client = client

    def _check(self, endpoint, body):
        result = _request(self.client, "POST", f"{BASE}/{endpoint}/", headers={"X-API-Key": self.key}, json=body)
        verified = _object(result.get("verification", {}))
        _require(result.get("status") is True and result.get("response_code") == "00"
                 and verified.get("status") == "VERIFIED")
        reference = verified.get("reference")
        _require(isinstance(reference, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,120}", reference) is not None)
        return reference, _object(result.get("data"))

    def verify(self, kind, number):
        if kind not in {"bvn", "nin"} or not re.fullmatch(r"[0-9]{11}", number):
            raise ProviderError("Approved Prembly sandbox identity fixture required")
        live_reference, live = self._check("liveliness_check", {"image": IMAGE_FIXTURE})
        score = live.get("confidence_in_percentage")
        _require(type(score) in (int, float) and 90 <= score <= 100)
        identity_reference, identity = self._check(f"{kind}_w_face", {"number": number, "image": IMAGE_FIXTURE})
        face = _object(identity.get("face_data", {}))
        _require(face.get("status") is True and face.get("response_code") == "00")
        return identity_reference, live_reference


def run_sandbox_kyc(session, user_id, kind):
    subjects = {subject.strip() for subject in os.getenv("PREMBLY_TEST_AUTH_SUBJECTS", "").split(",") if subject.strip()}
    provider = Prembly(os.getenv("PREMBLY_SECRET_KEY", ""))
    number = os.getenv(f"PREMBLY_TEST_{kind.upper()}", "")
    if not re.fullmatch(r"[0-9]{11}", number):
        raise FinanceError("prembly_configuration_missing")
    user = session.scalar(select(User).where(User.id == user_id).with_for_update())
    if user.auth_subject not in subjects:
        raise FinanceError("kyc_fixture_access_denied")
    if user.kyc_status == "verified":
        return "verified"
    if session.scalar(select(KycCheck).where(KycCheck.user_id == user_id, KycCheck.status == "pending").limit(1)):
        raise FinanceError("kyc_already_pending")
    check = KycCheck(user_id=user_id, provider="prembly", reference=uuid4().hex, status="pending")
    session.add(check)
    user.kyc_status = "pending"
    session.commit()
    # Neither registry data nor the fixture is persisted by PaySplit.
    try:
        identity, live = provider.verify(kind, number)
    except ProviderError:
        session.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()
        check.status = "action_required"
        user.kyc_status = "action_required"
        session.commit()
        raise
    session.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()
    check.status = user.kyc_status = "verified"
    user.kyc_tier = "sandbox_verified"
    session.add(Job(kind="kyc_evidence", reference=str(check.id), status="done",
                    payload={"identity_kind": kind, "identity_reference": identity, "liveness_reference": live}))
    from app.runtime import notify
    notify(session, user_id, f"kyc:{check.id}:verified", "kyc_verified")
    rearm_auto_cycles(session, user_id, trigger_reference=f"kyc:{check.id}")
    session.commit()
    return "verified"


def main():
    import argparse

    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description="Verify configured Prembly sandbox fixtures without saving user state")
    parser.add_argument("kind", choices=("bvn", "nin"))
    args = parser.parse_args()
    load_dotenv()
    try:
        provider = Prembly(os.getenv("PREMBLY_SECRET_KEY", ""))
        provider.verify(args.kind, os.getenv(f"PREMBLY_TEST_{args.kind.upper()}", ""))
    except ProviderError as error:
        suffix = f" (HTTP {error.status_code})" if error.status_code else ""
        parser.exit(2, f"{error}{suffix}\n")
    print("Prembly accepted the sandbox liveness and face-bound identity checks.")


if __name__ == "__main__":
    main()
