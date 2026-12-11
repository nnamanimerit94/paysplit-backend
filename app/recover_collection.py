"""Attach an existing provider test account after an ambiguous provisioning response."""
import argparse
from uuid import UUID

from app.config import Settings
from app.db import Database
from app.finance import FinanceError
from app.providers import ProviderError
from app.provisioning import attach_verified_account, find_provisioning
from app.runtime import env, hepaid, paystack


def recover(db, user_id: UUID, account_id: str | None):
    with db.session() as session:
        job = find_provisioning(session, user_id)
        payload = job.payload if job else {}
    if payload.get("provider") == "hepaid":
        reference = payload.get("external_reference")
        if reference != f"paysplit-va-{user_id.hex}" or account_id is not None:
            raise FinanceError("collection_recovery_reference_mismatch")
        domain = env("HEPAID_FIXTURE_EMAIL_DOMAIN")
        account = hepaid().verify_collection_account(reference, str(user_id), f"paysplit-{user_id.hex}@{domain}")
        with db.session() as session:
            return attach_verified_account(session, user_id, account, provider="hepaid", external_reference=reference)
    customer_code = payload.get("customer_code")
    if not customer_code:
        raise FinanceError("collection_customer_unconfirmed")
    if account_id is None:
        raise FinanceError("collection_account_id_required")
    account = paystack().verify_collection_account(account_id, customer_code)
    with db.session() as session:
        return attach_verified_account(session, user_id, account)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("user_id", type=UUID)
    parser.add_argument("account_id", nargs="?", help="Existing Paystack test virtual account ID")
    args = parser.parse_args()
    settings = Settings()
    if not settings.database_url:
        parser.exit(2, "Database configuration is missing.\n")
    db = Database(settings.database_url)
    try:
        recover(db, args.user_id, args.account_id)
    except (FinanceError, ProviderError) as error:
        parser.exit(2, f"{error}\n")
    finally:
        db.engine.dispose()
    print("Verified test account attached.")


if __name__ == "__main__":
    main()
