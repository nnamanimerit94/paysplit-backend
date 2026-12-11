"""Provision a HePaid organization-balance virtual account in test mode."""

import os
import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import runtime
from app.finance import FinanceError
from app.models import CollectionAccount, Job, User, Wallet
from app.provisioning import attach_verified_account, start_provisioning


def _test_identity() -> tuple[str, str] | None:
    enabled = os.getenv("HEPAID_ENABLE_TEST_IDENTITY_FIXTURE", "0")
    if enabled == "0":
        return None
    if enabled != "1":
        raise FinanceError("hepaid_identity_configuration_missing")
    kind = runtime.env("HEPAID_TEST_IDENTITY_TYPE")
    number = runtime.env("HEPAID_TEST_IDENTITY_NUMBER")
    if kind not in {"Bvn", "Nin"} or not re.fullmatch(r"[0-9]{11}", number):
        raise FinanceError("hepaid_identity_configuration_missing")
    return kind, number


def provision_hepaid_collection(session: Session, user_id: UUID) -> CollectionAccount:
    provider = runtime.hepaid()
    email_domain = runtime.env("HEPAID_FIXTURE_EMAIL_DOMAIN")
    identity = _test_identity()
    reference = f"paysplit-va-{user_id.hex}"
    existing = start_provisioning(session, user_id, provider="hepaid", external_reference=reference)
    if existing is not None:
        return existing

    account = provider.create_collection_account(
        reference=reference,
        customer_external_id=str(user_id),
        customer_email=f"paysplit-{user_id.hex}@{email_domain}",
        customer_name="PaySplit Sandbox",
        idempotency_key=reference,
        identity=identity,
    )
    return attach_verified_account(
        session, user_id, account, provider="hepaid", external_reference=reference,
    )


def provision_hepaid_savings(session: Session, user_id: UUID, wallet_id: UUID) -> None:
    if os.getenv("HEPAID_PROVIDER_SAVINGS", "0") != "1":
        raise FinanceError("provider_savings_unconfigured")
    provider = runtime.hepaid()
    email_domain = runtime.env("HEPAID_FIXTURE_EMAIL_DOMAIN")
    identity = _test_identity()
    session.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()
    wallet = session.scalar(select(Wallet).where(
        Wallet.id == wallet_id, Wallet.user_id == user_id, Wallet.archived_at.is_(None),
    ))
    if wallet is None:
        raise FinanceError("wallet_not_found")
    account = session.scalar(select(CollectionAccount).where(CollectionAccount.user_id == user_id))
    if account is None or account.provider != "hepaid" or account.status != "active":
        raise FinanceError("collection_account_unavailable")
    if wallet.provider_wallet_reference:
        return
    guard = session.scalar(select(Job).where(Job.kind == "hepaid_savings_provision", Job.reference == str(user_id)))
    if guard is not None:
        raise FinanceError("wallet_provisioning_already_started")
    reference = f"paysplit-wallet-{wallet_id.hex}"
    guard = Job(kind="hepaid_savings_provision", reference=str(user_id), status="reconciliation",
                payload={"wallet_id": str(wallet_id), "reference": reference})
    session.add(guard)
    session.commit()
    external = provider.create_savings_wallet(reference, str(user_id), f"paysplit-{user_id.hex}@{email_domain}", identity)
    session.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()
    session.refresh(wallet)
    if wallet.archived_at is not None:
        raise FinanceError("wallet_provisioning_state_conflict")
    wallet.provider_wallet_reference = external
    guard.status = "done"
    runtime.rearm_auto_cycles(session, user_id, trigger_reference=f"hepaid-wallet:{wallet_id}")
    session.commit()
