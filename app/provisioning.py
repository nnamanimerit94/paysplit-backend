"""Durable submission guard for collection accounts."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.finance import FinanceError
from app.models import CollectionAccount, Job, User
from app.providers import VirtualAccount

PROVISIONING_KIND = "collection_provision"


def find_collection(session: Session, user_id: UUID) -> CollectionAccount | None:
    return session.scalar(select(CollectionAccount).where(CollectionAccount.user_id == user_id))


def find_provisioning(session: Session, user_id: UUID) -> Job | None:
    return session.scalar(
        select(Job).where(Job.kind == PROVISIONING_KIND, Job.reference == str(user_id))
    )


def _lock_user(session: Session, user_id: UUID) -> None:
    session.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()


def start_provisioning(
    session: Session, user_id: UUID, *, provider: str = "paystack", external_reference: str | None = None,
) -> CollectionAccount | None:
    """Return an existing account or durably claim the right to send one request."""
    _lock_user(session, user_id)
    existing = find_collection(session, user_id)
    if existing is not None:
        session.commit()
        return existing

    if find_provisioning(session, user_id) is not None:
        raise FinanceError("collection_provisioning_already_started")
    # The worker never leases reconciliation jobs. Lease expiry alone cannot prove
    # whether a previous process submitted the request to the provider.
    if provider == "paystack" and external_reference is None:
        payload = {"phase": "customer_unconfirmed"}
    elif provider == "hepaid" and external_reference:
        payload = {"phase": "account_unconfirmed", "provider": provider, "external_reference": external_reference}
    else:
        raise FinanceError("collection_provisioning_state_conflict")
    session.add(Job(
        kind=PROVISIONING_KIND,
        reference=str(user_id),
        status="reconciliation",
        payload=payload,
    ))
    session.commit()
    return None


def remember_customer(session: Session, user_id: UUID, customer_code: str) -> None:
    _lock_user(session, user_id)
    job = find_provisioning(session, user_id)
    if (
        job is None or job.status != "reconciliation"
        or job.payload.get("provider", "paystack") != "paystack"
        or job.payload.get("phase") != "customer_unconfirmed"
    ):
        raise FinanceError("collection_provisioning_state_conflict")
    job.payload = {"phase": "account_unconfirmed", "customer_code": customer_code}
    session.commit()


def attach_verified_account(
    session: Session, user_id: UUID, account: VirtualAccount, *,
    provider: str = "paystack", external_reference: str | None = None,
) -> CollectionAccount:
    """Bind a verified provider result without sending a second creation request."""
    _lock_user(session, user_id)
    job = find_provisioning(session, user_id)
    if provider == "hepaid" and (
        job is None or job.payload.get("provider") != provider
        or not external_reference or job.payload.get("external_reference") != external_reference
    ):
        raise FinanceError("collection_provisioning_state_conflict")
    existing = find_collection(session, user_id)
    if existing is not None:
        if (
            existing.provider != provider
            or existing.provider_account_id != account.id
            or existing.provider_customer_code != account.customer_code
            or existing.account_number != account.account_number
        ):
            raise FinanceError("collection_provisioning_state_conflict")
        session.commit()
        return existing

    if (
        job is None
        or job.status != "reconciliation"
        or job.payload.get("phase") != "account_unconfirmed"
        or job.payload.get("provider", "paystack") != provider
    ):
        raise FinanceError("collection_provisioning_state_conflict")
    if provider == "paystack" and job.payload.get("customer_code") != account.customer_code:
        raise FinanceError("collection_provisioning_state_conflict")

    row = CollectionAccount(
        user_id=user_id, provider=provider, provider_account_id=account.id,
        provider_customer_code=account.customer_code, account_number=account.account_number,
        account_name=account.account_name, bank_name=account.bank_name,
    )
    session.add(row)
    job.status = "done"
    job.payload = {**job.payload, "phase": "complete", "customer_code": account.customer_code}
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise FinanceError("collection_provisioning_state_conflict") from None
    return row
