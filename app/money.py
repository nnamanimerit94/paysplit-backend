"""Authenticated money routes and verified provider ingress."""
import hashlib
import hmac
import json
import os
import re
from calendar import monthrange
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.auth import get_session, get_user
from app.finance import FinanceError, execution_receipt_totals, record_provider_event
from app.flutterwave_webhook import verify_webhook as verify_flutterwave_webhook
from app.hepaid_collection import provision_hepaid_collection, provision_hepaid_savings
from app.models import Execution, Journal, KycCheck, Notification, PayCycle, PayIn, TransferIntent, User
from app.providers import ProviderError
from app.prembly import run_sandbox_kyc
from app.provisioning import (
    attach_verified_account, find_collection, find_provisioning, remember_customer, start_provisioning,
)
from app.runtime import dojah, drain, env, finance, hepaid, paystack

router = APIRouter()
CurrentUser = Annotated[User, Depends(get_user)]
DBSession = Annotated[Session, Depends(get_session)]
PageSize = Annotated[int, Field(ge=1, le=100)]
PositiveMoney = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]


def _finance_user_id(user: CurrentUser, session: DBSession) -> UUID:
    user_id = user.id
    # The service owns its transaction. Release the authentication read first.
    session.rollback()
    return user_id


FinanceUserId = Annotated[UUID, Depends(_finance_user_id)]


class CycleSettings(BaseModel):
    payday: Annotated[int, Field(strict=True, ge=1, le=31)]
    expected_salary_kobo: PositiveMoney | None = None


class ExecutionRequest(BaseModel):
    cycle_id: UUID | None = None


class ConfirmedExecutionRequest(ExecutionRequest):
    preview_confirmation: Annotated[str | None, Field(
        pattern=r"^[0-9]{1,12}\.[0-9a-f]{64}$",
        description="Required for a new manual run. A previously accepted request can be replayed unchanged.",
    )] = None


class ExecutionPreview(BaseModel):
    cycle_id: UUID
    rules: list[dict]
    allocation_kobo: int
    reserve_kobo: int
    residual_kobo: int
    preview_confirmation: str


def _public_error(error):
    if isinstance(error, ProviderError):
        return HTTPException(502, "Sandbox provider request failed")
    status = 409
    if error.code.endswith(("unconfigured", "configuration_missing")):
        status = 503
    elif error.code == "split_preview_required":
        status = 422
    elif error.code == "kyc_required":
        status = 403
    elif error.code.endswith("not_found"):
        status = 404
    return HTTPException(status, {"code": error.code})


def _execution(row):
    return {
        "id": row.id, "cycle_id": row.cycle_id, "status": row.status,
        "allocated_kobo": row.allocated_kobo, "residual_after_fee_reserve_kobo": row.residual_kobo,
        "created_at": row.created_at, "trigger": row.trigger, "rules": row.rule_snapshot,
    }


def _collection(row):
    return {
        "id": row.id, "account_number": row.account_number, "account_name": row.account_name,
        "bank_name": row.bank_name, "currency": row.currency, "status": row.status,
        "provider": row.provider,
    }


@router.put("/me/pay-cycle", tags=["cycles"])
def configure_cycle(data: CycleSettings, user_id: FinanceUserId, request: Request):
    try:
        finance(request.app.state.db).configure_cycle(user_id, data.payday, data.expected_salary_kobo)
    except FinanceError as error:
        raise _public_error(error) from None
    return {**data.model_dump(), "timezone": "Africa/Lagos"}


@router.get("/pay-cycles", tags=["cycles"])
def get_cycles(user: CurrentUser, session: DBSession, limit: PageSize = 20, after: UUID | None = None):
    rows, cursor = _page(session, PayCycle, user.id, limit, after)
    return {"items": [{
        "id": row.id, "period": row.period, "income_kobo": row.income_kobo,
        "expected_salary_kobo": row.expected_salary_kobo, "executed_at": row.executed_at,
    } for row in rows], "next_cursor": cursor}


@router.get("/collection-account", tags=["collection"])
def get_collection(user: CurrentUser, session: DBSession):
    row = find_collection(session, user.id)
    if row is None:
        if find_provisioning(session, user.id) is not None:
            raise _public_error(FinanceError("collection_provisioning_already_started"))
        raise HTTPException(404, "Collection account not found")
    return _collection(row)


@router.post("/collection-account", status_code=201, tags=["collection"])
def create_collection(user: CurrentUser, session: DBSession):
    user_id = user.id
    if user.kyc_status != "verified":
        raise _public_error(FinanceError("kyc_required"))
    existing = find_collection(session, user_id)
    if existing:
        return _collection(existing)
    try:
        provider_name = os.getenv("PAYMENT_PROVIDER", "paystack")
        if provider_name == "hepaid":
            return _collection(provision_hepaid_collection(session, user_id))
        if provider_name != "paystack":
            raise FinanceError("payment_provider_configuration_missing")
        provider = paystack()
        # Use approved demo-bank fixture identity values. An account-specific email keeps provider
        # customers distinct while avoiding disclosure of the user's sign-in address.
        domain = env("PAYSTACK_FIXTURE_EMAIL_DOMAIN")
        first, last, phone = (
            env("PAYSTACK_FIXTURE_FIRST_NAME"), env("PAYSTACK_FIXTURE_LAST_NAME"), env("PAYSTACK_FIXTURE_PHONE"),
        )
        existing = start_provisioning(session, user_id)
        if existing is not None:
            return _collection(existing)
        customer = provider.create_customer(f"paysplit-{user_id.hex}@{domain}", first, last, phone)
        remember_customer(session, user_id, customer)
        account = provider.create_collection_account(customer)
        return _collection(attach_verified_account(session, user_id, account))
    except (ProviderError, FinanceError) as error:
        raise _public_error(error) from None


@router.get("/kyc", tags=["kyc"])
def get_kyc(user: CurrentUser):
    return {"status": user.kyc_status, "tier": user.kyc_tier}


@router.post("/kyc", status_code=202, tags=["kyc"])
def start_kyc(user: CurrentUser, session: DBSession, identity_kind: Literal["bvn", "nin"] | None = None):
    if os.getenv("KYC_PROVIDER", "dojah") == "prembly":
        if identity_kind is None:
            raise HTTPException(422, "Select bvn or nin")
        try:
            return {"status": run_sandbox_kyc(session, user.id, identity_kind), "provider": "prembly"}
        except FinanceError as error:
            if error.code == "kyc_fixture_access_denied":
                raise HTTPException(403, "Sandbox identity flow unavailable for this account") from None
            raise _public_error(error) from None
        except ProviderError as error:
            raise _public_error(error) from None
    user = session.scalar(select(User).where(User.id == user.id).with_for_update())
    if user.kyc_status == "verified":
        raise HTTPException(409, "User is already verified")
    pending = session.scalar(select(KycCheck).where(KycCheck.user_id == user.id, KycCheck.status == "pending"))
    reference = pending.reference if pending else uuid4().hex
    try:
        config = dojah().widget_config(reference)
    except (FinanceError, ProviderError) as error:
        raise _public_error(error) from None
    if pending is None:
        session.add(KycCheck(user_id=user.id, provider="dojah", reference=reference, status="pending"))
        user.kyc_status = "pending"
    session.commit()
    return {"status": "pending", "widget": config}


@router.post("/split-executions/preview", tags=["splits"], response_model=ExecutionPreview)
def preview_split(data: ExecutionRequest, user_id: FinanceUserId, request: Request):
    try:
        return finance(request.app.state.db).preview_execution(user_id, data.cycle_id)
    except FinanceError as error:
        raise _public_error(error) from None


@router.post("/split-executions", status_code=202, tags=["splits"],
             responses={409: {"description": "Stale preview, conflicting execution or idempotency key"}})
def execute_split(
    data: ConfirmedExecutionRequest, user_id: FinanceUserId, request: Request,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
):
    database = request.app.state.db
    try:
        result = finance(database).execute(
            user_id, cycle_id=data.cycle_id, idempotency_key=key,
            preview_confirmation=data.preview_confirmation, require_preview=True,
        )
    except FinanceError as error:
        raise _public_error(error) from None
    return _execution(result)


def _owned(session, model, identifier, user_id):
    row = session.scalar(select(model).where(model.id == identifier, model.user_id == user_id))
    if row is None:
        raise HTTPException(404, "Resource not found")
    return row


def _page(session, model, user_id, limit, after):
    statement = select(model).where(model.user_id == user_id)
    if after is not None:
        statement = statement.where(model.id > after)
    rows = list(session.scalars(statement.order_by(model.id).limit(limit + 1)))
    return rows[:limit], rows[limit - 1].id if len(rows) > limit else None


@router.get("/split-executions", tags=["splits"])
def executions(user: CurrentUser, session: DBSession, limit: PageSize = 20, after: UUID | None = None):
    rows, cursor = _page(session, Execution, user.id, limit, after)
    return {"items": [_execution(row) for row in rows], "next_cursor": cursor}


@router.get("/split-executions/{execution_id}", tags=["splits"])
def execution(execution_id: UUID, user: CurrentUser, session: DBSession):
    return _execution(_owned(session, Execution, execution_id, user.id))


@router.get("/receipts/{execution_id}", tags=["history"])
def receipt(execution_id: UUID, user: CurrentUser, session: DBSession):
    row = _owned(session, Execution, execution_id, user.id)
    transfers = session.scalars(select(TransferIntent).where(
        TransferIntent.execution_id == row.id, TransferIntent.user_id == user.id,
    ).order_by(TransferIntent.id)).all()
    return {**_execution(row), "currency": "NGN", "posted_totals": execution_receipt_totals(session, row, transfers), "items": [{
        "id": item.id, "destination": item.destination_kind, "amount_kobo": item.amount_kobo,
        "actual_fee_kobo": item.actual_fee_kobo, "status": item.status,
    } for item in transfers]}


@router.get("/balances", tags=["history"])
def balances(user_id: FinanceUserId, request: Request):
    return finance(request.app.state.db).balance(user_id)


@router.get("/dashboard", tags=["history"])
def dashboard(user: CurrentUser, session: DBSession, request: Request):
    user_id = user.id
    today = datetime.now(ZoneInfo("Africa/Lagos")).date()
    year, month = today.year, today.month
    expected = date(year, month, min(user.payday, monthrange(year, month)[1]))
    if expected < today:
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        expected = date(year, month, min(user.payday, monthrange(year, month)[1]))
    account = find_collection(session, user.id)
    salary = session.scalar(select(func.coalesce(func.sum(PayIn.amount_kobo), 0)).where(PayIn.user_id == user.id))
    recent = list(session.scalars(select(Execution).where(Execution.user_id == user.id)
                                 .order_by(Execution.created_at.desc(), Execution.id.desc()).limit(5)))
    response = {
        "kyc_status": user.kyc_status,
        "collection_account": _collection(account) if account else None,
        "confirmed_lifetime_salary_kobo": int(salary),
        "next_expected_salary_date": expected,
        "recent_executions": [_execution(execution) for execution in recent],
    }
    session.rollback()
    response["balances"] = finance(request.app.state.db).balance(user_id)
    return response


@router.get("/statements", tags=["history"])
def statements(user: CurrentUser, session: DBSession, limit: PageSize = 20, after: UUID | None = None):
    rows, cursor = _page(session, Journal, user.id, limit, after)
    return {"items": [{
        "id": row.id, "kind": row.kind, "amount_kobo": row.amount_kobo, "currency": row.currency,
        "debit": row.debit_account, "credit": row.credit_account, "created_at": row.created_at,
    } for row in rows], "next_cursor": cursor}


@router.get("/notifications", tags=["notifications"])
def notifications(user: CurrentUser, session: DBSession, limit: PageSize = 20, after: UUID | None = None):
    rows, cursor = _page(session, Notification, user.id, limit, after)
    return {"items": [{
        "id": row.id, "event": row.event, "email_accepted": row.provider_delivery_id is not None,
        "created_at": row.created_at,
    } for row in rows], "next_cursor": cursor}


@router.post("/wallets/{wallet_id}/provider-account", tags=["wallets"])
def provision_savings(wallet_id: UUID, user: CurrentUser, session: DBSession):
    try:
        provision_hepaid_savings(session, user.id, wallet_id)
    except (FinanceError, ProviderError) as error:
        raise _public_error(error) from None
    return {"wallet_id": wallet_id, "provider": "hepaid", "status": "active"}


@router.post("/webhooks/{provider_name}", status_code=200, tags=["webhooks"])
async def webhook(provider_name: str, request: Request):
    if provider_name not in {"paystack", "dojah", "hepaid", "flutterwave"}:
        raise HTTPException(404)
    if request.app.state.db is None:
        raise HTTPException(503)
    if provider_name == "flutterwave":
        secret = os.getenv("FLUTTERWAVE_SANDBOX_WEBHOOK_SECRET", "")
        if len(secret) < 32:
            raise HTTPException(503)
        verify_signature = lambda body, headers: verify_flutterwave_webhook(body, headers, secret)
    else:
        try:
            provider = {"paystack": paystack, "dojah": dojah, "hepaid": hepaid}[provider_name]()
        except (FinanceError, ProviderError):
            raise HTTPException(503) from None
        verify_signature = provider.verify_webhook
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 262144:
            raise HTTPException(413)
        raw.extend(chunk)
    body = bytes(raw)
    if not verify_signature(body, request.headers):
        raise HTTPException(401, "Invalid signature")
    try:
        document = json.loads(body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise HTTPException(400, "Invalid JSON") from None
    if not isinstance(document, dict):
        raise HTTPException(400, "Invalid event")
    if provider_name == "flutterwave":
        return await _record_flutterwave_evidence(request, document)
    if provider_name == "hepaid":
        kind, event_key = document.get("type"), document.get("id")
        if (document.get("mode") != "Test" or not isinstance(event_key, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", event_key)
                or request.headers.get("HePaid-Event-Id") != event_key
                or request.headers.get("HePaid-Event-Type") != kind):
            raise HTTPException(400, "Invalid HePaid event")
        if kind not in ("virtual_account.credited", "transfer.succeeded", "transfer.failed",
                        "transfer.reversed", "refund.succeeded"):
            return {"accepted": True}
        data = document.get("data")
        if not isinstance(data, dict):
            raise HTTPException(400, "Invalid HePaid event")
        payload = {}
        if kind.startswith("transfer."):
            reference = data.get("reference")
        else:
            transaction = data.get("transaction")
            if not isinstance(transaction, dict):
                raise HTTPException(400, "Invalid HePaid transaction")
            reference = transaction.get("reference")
            if kind == "refund.succeeded":
                refund = data.get("refund")
                if not isinstance(refund, dict) or not isinstance(refund.get("id"), str):
                    raise HTTPException(400, "Invalid HePaid refund")
                payload = {"refund_id": refund["id"]}
            else:
                account_id, amount = transaction.get("virtualAccountId"), transaction.get("amountPaid")
                if not isinstance(account_id, str) or type(amount) is not int or not 1 <= amount < 2**63:
                    raise HTTPException(400, "Invalid HePaid credit")
                payload = {"account_id": account_id, "amount": amount}
    elif provider_name == "paystack":
        kind = document.get("event")
        if kind not in ("charge.success", "transfer.success", "transfer.failed", "transfer.reversed", "refund.processed"):
            return {"accepted": True}
        data = document.get("data")
        if not isinstance(data, dict):
            raise HTTPException(400, "Invalid event")
        if kind == "refund.processed":
            reference = data.get("transaction_reference")
            refund_reference = data.get("refund_reference")
            if data.get("domain") != "test" or data.get("currency") != "NGN":
                raise HTTPException(400, "Invalid sandbox refund")
            if refund_reference is not None and (
                not isinstance(refund_reference, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", refund_reference)
            ):
                raise HTTPException(400, "Invalid refund reference")
            payload = {"refund_reference": refund_reference}
            event_key = hashlib.sha256(body if refund_reference is None else
                                       f"{kind}:{reference}:{refund_reference}".encode()).hexdigest()
        else:
            reference = data.get("reference")
            amount = data.get("amount")
            if kind == "charge.success" and (type(amount) is not int or not 1 <= amount < 2**63):
                raise HTTPException(400, "Invalid amount")
            payload = {"amount": amount} if kind == "charge.success" else {}
            event_key = hashlib.sha256(f"{kind}:{reference}".encode()).hexdigest()
    else:
        kind = "kyc.verification"
        data = document.get("data") if isinstance(document.get("data"), dict) else document
        reference = data.get("reference_id")
        payload = {}
        event_key = hashlib.sha256(body).hexdigest()
    if not isinstance(reference, str) or not re.fullmatch(r"[A-Za-z0-9_.=:\-]{1,120}", reference):
        raise HTTPException(400, "Invalid reference")
    await run_in_threadpool(
        record_provider_event, request.app.state.db, provider=provider_name, event_key=event_key,
        event_type=kind, provider_reference=reference, payload=payload,
    )
    return {"accepted": True}


async def _record_flutterwave_evidence(request, document):
    kind, event_key = document.get("type"), document.get("id")
    if (not isinstance(kind, str) or not re.fullmatch(r"[a-z_.]{1,80}", kind)
            or not isinstance(event_key, str) or not re.fullmatch(r"wbk_[A-Za-z0-9_-]{1,120}", event_key)):
        raise HTTPException(400, "Invalid Flutterwave event")
    if not kind.startswith(("charge.", "transfer.")):
        return {"accepted": True}
    data = document.get("data")
    reference = data.get("id") if isinstance(data, dict) else None
    if not isinstance(reference, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", reference):
        raise HTTPException(400, "Invalid Flutterwave provider reference")
    # An authenticated notification is evidence. A provider read-back must prove spendable funds.
    await run_in_threadpool(
        record_provider_event, request.app.state.db, provider="flutterwave", event_key=event_key,
        event_type=kind, provider_reference=reference, payload={}, enqueue_processing=False,
    )
    return {"accepted": True}


@router.post("/internal/dispatch", include_in_schema=False)
def dispatch(request: Request, authorization: Annotated[str, Header()] = ""):
    try:
        secret = env("DISPATCH_TOKEN")
    except FinanceError:
        raise HTTPException(503) from None
    if len(secret) < 32 or not hmac.compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(401)
    if request.app.state.db is None:
        raise HTTPException(503)
    try:
        return {"claimed": drain(request.app.state.db)}
    except FinanceError as error:
        raise _public_error(error) from None
