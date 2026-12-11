"""Authorized oversight and sandbox salary-test handoff."""

import hashlib
import logging
import os
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import ProfileInput, UserView, update_profile
from app.auth import get_session, get_user, is_admin_subject
from app.models import (
    Beneficiary, CollectionAccount, Execution, Job, KycCheck, PayIn, PayInRefund, SplitRule, TransferIntent,
    User, Wallet,
)

router = APIRouter(prefix="/admin", tags=["admin"])
logger = logging.getLogger("uvicorn.error")
RUN_KIND = "admin_salary_test"
MATCH_KIND = "admin_salary_test_match"
SANDBOX_PROVIDERS = {"hepaid", "paystack"}
DB = Annotated[Session, Depends(get_session)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def require_admin(request: Request, user: Annotated[User, Depends(get_user)]) -> User:
    route = request.scope["route"]
    if not is_admin_subject(user.auth_subject):
        logger.warning("admin_access_denied actor=%s route=%s", user.id, route.name)
        raise HTTPException(403, "Administrator access required")
    logger.info("admin_access actor=%s route=%s", user.id, route.name)
    return user


Admin = Annotated[User, Depends(require_admin)]


@router.get("/me/profile", response_model=UserView)
def admin_profile(admin: Admin):
    return admin


@router.put("/me/profile", response_model=UserView)
def update_admin_profile(body: ProfileInput, admin: Admin, session: DB):
    return update_profile(body, admin, session)


class SalaryTestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    amount_kobo: Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]


class SalaryTestMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_reference: Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.=:-]+$")]


def _paginate(session, model, statement, after, limit):
    if after is not None:
        statement = statement.where(model.id > after)
    rows = list(session.scalars(statement.order_by(model.id).limit(limit + 1)))
    return rows[:limit], rows[limit - 1].id if len(rows) > limit else None


def _collection(session, user_id):
    return session.scalar(select(CollectionAccount).where(CollectionAccount.user_id == user_id))


def _eligibility(user, account):
    if user.kyc_status != "verified":
        return "verification_required"
    if account is None or account.status != "active":
        return "active_collection_account_required"
    if account.provider not in SANDBOX_PROVIDERS:
        return "sandbox_provider_required"
    return None


def _user_view(user, account):
    reason = _eligibility(user, account)
    return {
        "id": user.id, "email": user.email, "kyc_status": user.kyc_status, "kyc_tier": user.kyc_tier,
        "payday": user.payday, "salary_test_eligible": reason is None, "ineligibility_reason": reason,
    }


def _rule_view(rule):
    return {
        "id": rule.id, "name": rule.name, "kind": rule.kind, "amount_kobo": rule.amount_kobo,
        "percentage_bps": rule.percentage_bps, "wallet_id": rule.wallet_id,
        "beneficiary_id": rule.beneficiary_id, "priority": getattr(rule, "priority", None),
        "status": "archived" if rule.archived_at else getattr(rule, "status", "active"),
    }


def _execution_view(session, execution):
    intents = session.scalars(
        select(TransferIntent).where(TransferIntent.execution_id == execution.id)
    )
    by_id = {}
    by_destination = {}
    for transfer in intents:
        by_id[str(transfer.id)] = transfer
        key = (transfer.destination_kind, str(transfer.destination_id))
        # Older snapshots lack intent IDs. Only use a destination match when unique.
        by_destination[key] = transfer if key not in by_destination else None
    breakdown = []
    for rule in execution.rule_snapshot:
        kind, destination_id = rule.get("destination_kind"), rule.get("destination_id")
        transfer = (
            by_id.get(rule["transfer_intent_id"]) if "transfer_intent_id" in rule
            else by_destination.get((kind, destination_id))
        )
        breakdown.append({
            "rule_id": rule.get("rule_id"), "name": rule.get("name"), "priority": rule.get("priority"),
            "destination": {"kind": kind, "id": destination_id},
            "requested_kobo": rule.get("requested_kobo", rule.get("allocation_kobo")),
            "available_kobo": rule.get("available_kobo"),
            "planned_kobo": rule.get("allocation_kobo", rule.get("allocated_kobo")),
            "confirmed_kobo": transfer.amount_kobo if transfer and transfer.status == "settled" else 0,
            "status": transfer.status if transfer else rule.get("status", "unconfirmed"),
            "reason": transfer.failure_code if transfer else rule.get("skip_reason"),
        })
    return {
        "id": execution.id, "cycle_id": execution.cycle_id, "status": execution.status,
        "trigger": getattr(execution, "trigger", "legacy"),
        "created_at": execution.created_at, "planned_allocation_kobo": execution.allocated_kobo,
        "remaining_after_reservation_kobo": execution.residual_kobo, "breakdown": breakdown,
    }


def _pay_in_view(row, refunded_kobo=0):
    return {
        "id": row.id, "user_id": row.user_id, "cycle_id": row.cycle_id,
        "provider": row.provider, "provider_reference": row.provider_reference,
        "amount_kobo": row.amount_kobo, "fee_kobo": row.fee_kobo, "currency": row.currency,
        "received_at": row.received_at, "refunded_kobo": refunded_kobo,
        "status": "refunded" if refunded_kobo >= row.amount_kobo else
        ("partially_refunded" if refunded_kobo else "confirmed"),
    }


def _refunded_subquery():
    return select(func.coalesce(func.sum(PayInRefund.amount_kobo), 0)).where(
        PayInRefund.pay_in_id == PayIn.id,
    ).correlate(PayIn).scalar_subquery()


@router.get("/overview")
def overview(admin: Admin, session: DB):
    total, verified = session.execute(select(
        func.count(User.id), func.count(User.id).filter(User.kyc_status == "verified"),
    )).one()
    salary = session.scalar(select(func.coalesce(func.sum(PayIn.amount_kobo), 0)))
    refunded = session.scalar(select(func.coalesce(func.sum(PayInRefund.amount_kobo), 0)))
    return {
        "registered_users": total, "verified_users": verified, "unverified_users": total - verified,
        "gross_confirmed_salary_kobo": salary, "refunded_salary_kobo": refunded, "currency": "NGN",
    }


@router.get("/users")
def users(
    admin: Admin, session: DB, limit: PageSize = 20, after: UUID | None = None,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    verification: Annotated[str | None, Query(max_length=32)] = None,
):
    statement = select(User)
    if search:
        match = User.email.icontains(search, autoescape=True)
        try:
            user_id = UUID(search)
        except ValueError:
            pass
        else:
            match = or_(match, User.id == user_id)
        statement = statement.where(match)
    if verification is not None:
        statement = statement.where(User.kyc_status == verification)
    rows, cursor = _paginate(session, User, statement, after, limit)
    accounts = {
        account.user_id: account for account in session.scalars(
            select(CollectionAccount).where(CollectionAccount.user_id.in_([row.id for row in rows]))
        )
    }
    return {"items": [_user_view(row, accounts.get(row.id)) for row in rows], "next_cursor": cursor}


@router.get("/users/{user_id}")
def user_detail(user_id: UUID, admin: Admin, session: DB):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    account = _collection(session, user_id)
    check = session.scalar(select(KycCheck).where(KycCheck.user_id == user_id)
                           .order_by(KycCheck.created_at.desc(), KycCheck.id.desc()).limit(1))
    evidence = None
    if check is not None and check.provider == "prembly" and check.status == "verified":
        evidence = session.scalar(select(Job).where(
            Job.kind == "kyc_evidence", Job.reference == str(check.id), Job.status == "done",
        ))
    verification = {
        "provider": check.provider if check else None,
        "identity_status": "verified" if evidence and evidence.payload.get("identity_reference") else "unavailable",
        "liveness_status": "verified" if evidence and evidence.payload.get("liveness_reference") else "unavailable",
    }
    return {
        **_user_view(user, account),
        "verification": verification,
        "collection_account": None if account is None else {
            "id": account.id, "status": account.status, "provider": account.provider,
            "bank_name": account.bank_name, "account_last_four": account.account_number[-4:],
            "available_kobo": account.available_kobo, "reserved_kobo": account.reserved_kobo,
        },
    }


@router.get("/users/{user_id}/{resource}")
def user_resources(
    user_id: UUID, resource: Literal["wallets", "beneficiaries", "split-rules", "executions"],
    admin: Admin, session: DB, limit: PageSize = 20, after: UUID | None = None,
):
    if session.get(User, user_id) is None:
        raise HTTPException(404, "User not found")
    model = {"wallets": Wallet, "beneficiaries": Beneficiary, "split-rules": SplitRule, "executions": Execution}[resource]
    rows, cursor = _paginate(session, model, select(model).where(model.user_id == user_id), after, limit)
    if resource == "split-rules":
        items = [_rule_view(row) for row in rows]
    elif resource == "executions":
        items = [_execution_view(session, row) for row in rows]
    else:
        ids = [row.id for row in rows]
        field = SplitRule.wallet_id if resource == "wallets" else SplitRule.beneficiary_id
        rules = {getattr(rule, field.key): _rule_view(rule) for rule in session.scalars(
            select(SplitRule).where(SplitRule.user_id == user_id, field.in_(ids), SplitRule.archived_at.is_(None))
        )}
        items = []
        for row in rows:
            item = {
                "id": row.id, "name": row.name, "category": getattr(row, "category", None),
                "archived": row.archived_at is not None, "split_rule": rules.get(row.id),
            }
            if resource == "beneficiaries":
                item.update(bank_code=row.bank_code, account_last_four=row.account_number[-4:])
            else:
                item.update(currency=row.currency, target_kobo=getattr(row, "target_kobo", None))
            items.append(item)
    return {"items": items, "next_cursor": cursor}


@router.get("/salary-transactions")
def salary_transactions(
    admin: Admin, session: DB, user_id: UUID | None = None, limit: PageSize = 20,
    after: UUID | None = None, received_from: AwareDatetime | None = None, received_until: AwareDatetime | None = None,
    search: Annotated[str | None, Query(min_length=1, max_length=120)] = None,
    status: Literal["confirmed", "partially_refunded", "refunded"] | None = None,
):
    refunded = _refunded_subquery()
    if received_from is not None and received_until is not None and received_from >= received_until:
        raise HTTPException(422, "Invalid salary transaction date range")
    statement = select(PayIn, refunded.label("refunded_kobo")).order_by(PayIn.id).limit(limit + 1)
    if user_id is not None:
        statement = statement.where(PayIn.user_id == user_id)
    if after is not None:
        statement = statement.where(PayIn.id > after)
    if received_from is not None:
        statement = statement.where(PayIn.received_at >= received_from)
    if received_until is not None:
        statement = statement.where(PayIn.received_at < received_until)
    if search is not None:
        statement = statement.where(PayIn.provider_reference.icontains(search, autoescape=True))
    if status == "confirmed":
        statement = statement.where(refunded == 0)
    elif status == "partially_refunded":
        statement = statement.where(refunded > 0, refunded < PayIn.amount_kobo)
    elif status == "refunded":
        statement = statement.where(refunded >= PayIn.amount_kobo)
    rows = list(session.execute(statement))
    return {
        "items": [_pay_in_view(row, amount) for row, amount in rows[:limit]],
        "next_cursor": rows[limit - 1][0].id if len(rows) > limit else None,
    }


@router.get("/salary-transactions/{pay_in_id}")
def salary_detail(pay_in_id: UUID, admin: Admin, session: DB):
    found = session.execute(
        select(PayIn, _refunded_subquery()).where(PayIn.id == pay_in_id)
    ).one_or_none()
    if found is None:
        raise HTTPException(404, "Salary transaction not found")
    row, refunded = found
    execution = session.scalar(select(Execution).where(
        Execution.user_id == row.user_id, Execution.cycle_id == row.cycle_id,
    )) if row.cycle_id is not None else None
    return {
        **_pay_in_view(row, refunded),
        "associated_cycle_execution": _execution_view(session, execution) if execution is not None else None,
    }


def _require_test_enabled():
    if os.getenv("ADMIN_TEST_PAYIN_ENABLED", "0") != "1":
        raise HTTPException(503, "Sandbox salary test actions are disabled")


def _run_view(row):
    return {
        "id": row.id, "status": row.status, "user_id": row.payload["user_id"],
        "administrator_id": row.payload["administrator_id"], "amount_kobo": row.payload["amount_kobo"],
        "provider": row.payload["provider"], "currency": "NGN", "created_at": row.created_at,
        "confirmed_pay_in_id": row.payload.get("confirmed_pay_in_id"),
        "collection_account_id": row.payload["collection_account_id"],
        "provider_reference": row.payload.get("provider_reference"),
    }


@router.post("/salary-test-runs", status_code=202)
def request_salary_test(
    body: SalaryTestInput, admin: Admin, session: DB,
    idempotency_key: Annotated[str, Header(min_length=1, max_length=120, pattern=r"^[!-~]+$")],
):
    _require_test_enabled()
    administrator_id = admin.id
    reference = f"{administrator_id}:{hashlib.sha256(idempotency_key.encode('ascii')).hexdigest()}"
    match = select(Job).where(Job.kind == RUN_KIND, Job.reference == reference)
    row = session.scalar(match)
    if row is None:
        user = session.scalar(select(User).where(User.id == body.user_id).with_for_update())
        if user is None:
            raise HTTPException(404, "User not found")
        account = _collection(session, user.id)
        reason = _eligibility(user, account)
        if reason is not None:
            raise HTTPException(409, {"code": reason})
        if account.provider != os.getenv("PAYMENT_PROVIDER", "paystack"):
            raise HTTPException(409, {"code": "collection_provider_configuration_mismatch"})
        row = Job(kind=RUN_KIND, reference=reference, status="awaiting_provider", payload={
            "user_id": str(user.id), "administrator_id": str(administrator_id), "amount_kobo": body.amount_kobo,
            "provider": account.provider, "collection_account_id": str(account.id),
        })
        session.add(row)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            row = session.scalar(match)
            if row is None:
                raise
    if (row.payload["user_id"], row.payload["amount_kobo"]) != (str(body.user_id), body.amount_kobo):
        raise HTTPException(409, "Idempotency key already used for different salary test details")
    return {
        **_run_view(row),
        "provider_submission": "manual_sandbox_handoff",
        "next_step": "Use the provider-approved simulator in test mode and link its verified pay-in reference.",
    }


@router.get("/salary-test-runs")
def salary_test_runs(admin: Admin, session: DB, limit: PageSize = 20, after: UUID | None = None):
    rows, cursor = _paginate(session, Job, select(Job).where(Job.kind == RUN_KIND), after, limit)
    return {"items": [_run_view(row) for row in rows], "next_cursor": cursor}


@router.get("/salary-test-runs/{run_id}")
def salary_test_detail(run_id: UUID, admin: Admin, session: DB):
    row = session.scalar(select(Job).where(Job.kind == RUN_KIND, Job.id == run_id))
    if row is None:
        raise HTTPException(404, "Salary test run not found")
    pay_in_id = row.payload.get("confirmed_pay_in_id")
    return {
        **_run_view(row),
        "confirmed_salary": salary_detail(UUID(pay_in_id), admin, session) if pay_in_id else None,
    }


@router.put("/salary-test-runs/{run_id}/provider-reference")
def link_verified_pay_in(run_id: UUID, body: SalaryTestMatch, admin: Admin, session: DB):
    _require_test_enabled()
    row = session.scalar(select(Job).where(Job.kind == RUN_KIND, Job.id == run_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Salary test run not found")
    if row.status == "provider_confirmed":
        if row.payload["provider_reference"] != body.provider_reference:
            raise HTTPException(409, "Salary test run already linked")
        return _run_view(row)

    verified = session.scalar(select(PayIn.id).where(
        PayIn.provider == row.payload["provider"], PayIn.provider_reference == body.provider_reference,
        PayIn.user_id == UUID(row.payload["user_id"]),
        PayIn.collection_account_id == UUID(row.payload["collection_account_id"]),
        PayIn.amount_kobo == row.payload["amount_kobo"], PayIn.currency == "NGN",
        PayIn.received_at >= row.created_at,
    ))
    if verified is None:
        raise HTTPException(409, "No matching confirmed sandbox salary transaction")

    session.add(Job(kind=MATCH_KIND, reference=str(verified), status="done", payload={
        "run_id": str(row.id), "confirmed_by": str(admin.id),
    }))
    row.status = "provider_confirmed"
    row.payload = {**row.payload, "confirmed_pay_in_id": str(verified), "provider_reference": body.provider_reference}
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Confirmed salary transaction already linked") from None
    return _run_view(row)
