"""Sandbox orchestration and durable job dispatch."""
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID

from dotenv import load_dotenv
from sqlalchemy import select

from app.email_transport import ZeptoMailSMTP
from app.hepaid import HePaid
from app.finance import FinanceError, FinanceService, claim_jobs, enqueue_job, finish_job, rearm_auto_cycles
from app.models import CollectionAccount, Job, KycCheck, Notification, ProviderEvent, TransferIntent, User
from app.providers import Dojah, Paystack, ProviderError, Resend, _integer, _object, _text

load_dotenv()


def env(key):
    value = os.getenv(key)
    if not value:
        raise FinanceError("provider_configuration_missing")
    return value


def finance(db):
    limit = os.getenv("VERIFIED_CYCLE_LIMIT_KOBO")
    fee = os.getenv("TRANSFER_FEE_RESERVE_KOBO")
    return FinanceService(
        db, {"sandbox_verified": int(limit)} if limit else {}, int(fee) if fee else None,
        provider_backed_savings=os.getenv("HEPAID_PROVIDER_SAVINGS", "0") == "1",
    )


def hepaid():
    return HePaid(env("HEPAID_SECRET_KEY"), webhook_secret=os.getenv("HEPAID_WEBHOOK_SECRET", ""))


def paystack():
    return Paystack(env("PAYSTACK_SECRET_KEY"), webhook_secret=os.getenv("PAYSTACK_WEBHOOK_SECRET", ""))


def dojah():
    return Dojah(
        env("DOJAH_APP_ID"), env("DOJAH_SECRET_KEY"), env("DOJAH_WIDGET_ID"),
        public_key=os.getenv("DOJAH_PUBLIC_KEY", ""), webhook_secret=os.getenv("DOJAH_WEBHOOK_SECRET", ""),
    )


def notify(session, user_id, reference, event):
    enqueue_job(session, "notify", reference, {"user_id": str(user_id), "event": event})


def notification_transport():
    backend = os.getenv("NOTIFICATION_EMAIL_BACKEND", "resend")
    if backend == "resend":
        return Resend(env("RESEND_API_KEY"), env("RESEND_SENDER"))
    if backend != "zeptomail":
        raise FinanceError("email_provider_configuration_missing")
    host = os.getenv("ZEPTOMAIL_SMTP_HOST", "smtp.zeptomail.com")
    port = os.getenv("ZEPTOMAIL_SMTP_PORT", "587")
    if host != "smtp.zeptomail.com" or port not in {"465", "587"}:
        raise FinanceError("email_provider_configuration_missing")
    return ZeptoMailSMTP(
        host, int(port), os.getenv("ZEPTOMAIL_SMTP_USERNAME", "emailapikey"),
        env("ZEPTOMAIL_SMTP_PASSWORD"), env("ZEPTOMAIL_FROM_EMAIL"),
    )


def _notify(db, job):
    messages = {
        "salary_received": "A salary payment was credited to your PaySplit collection balance.",
        "transfer_receipt": "A beneficiary transfer settled. Your receipt is available in PaySplit.",
        "split_completed": "Your salary split completed.",
        "split_partially_completed": "Your salary split completed with skipped or failed allocations.",
        "transfer_failed": "A transfer from your salary split failed or was reversed.",
        "kyc_verified": "Your verification was approved.",
        "kyc_failed": "Your verification was unsuccessful.",
        "insufficient_funds": "Your split is on hold because confirmed funds do not cover it.",
    }
    with db.session.begin() as session:
        row = session.scalar(select(Notification).where(Notification.reference == job.reference))
        if row is None:
            row = Notification(user_id=UUID(job.payload["user_id"]), reference=job.reference, event=job.payload["event"])
            session.add(row)
            session.flush()
        user = session.get(User, row.user_id)
        if row.provider_delivery_id or not user.email:
            return
        email, event, notification_id = user.email, row.event, row.id
        created = row.created_at.replace(tzinfo=UTC) if not row.created_at.tzinfo else row.created_at
    if datetime.now(UTC) - created >= timedelta(hours=23):
        raise FinanceError("email_reconciliation_required")
    text = messages[event]
    delivery = notification_transport().send_email(
        email, "PaySplit notification", text, str(notification_id),
    )
    with db.session.begin() as session:
        session.get(Notification, notification_id).provider_delivery_id = delivery


def _transfer(db, reference, *, dispatch):
    service = finance(db)
    intent = service.get_transfer(reference)
    with db.session() as session:
        provider_name = session.scalar(select(CollectionAccount.provider).where(
            CollectionAccount.user_id == intent.user_id,
        ))
    if provider_name == "hepaid":
        return _hepaid_transfer(service, intent, dispatch=dispatch)
    if provider_name != "paystack":
        raise FinanceError("collection_provider_unavailable")
    provider = paystack()
    if intent.destination_kind != "beneficiary" or (dispatch and intent.status in {"settled", "reversed", "failed"}):
        return
    if intent.status == "queued" and dispatch:
        destination = intent.destination_snapshot
        code = destination.get("provider_recipient_code") or provider.create_recipient(
            destination["name"], destination["account_number"], destination["bank_code"],
        )
        intent, send = service.transfer_for_dispatch(reference, provider_recipient_code=code)
        if send:
            provider.initiate_transfer(reference, intent.amount_kobo, intent.provider_recipient_code)
    verified = provider.verify_transfer(reference)
    if not intent.provider_recipient_code or verified.recipient_code != intent.provider_recipient_code:
        raise FinanceError("transfer_recipient_mismatch")
    status = {
        "success": "success", "failed": "failed", "reversed": "reversed",
        "pending": "pending", "received": "pending", "processing": "pending",
        "ongoing": "pending", "otp": "pending", "queued": "pending",
    }.get(verified.status, "unknown")
    result = service.apply_transfer_status(
        reference, status=status, currency="NGN", amount_kobo=verified.amount, fee_kobo=verified.fees,
        provider_recipient_code=verified.recipient_code,
    )
    if result.status not in {"settled", "failed", "reversed"}:
        raise FinanceError("transfer_confirmation_pending")


def _hepaid_transfer(service, intent, *, dispatch):
    if dispatch and intent.status in {"settled", "failed", "reversed"}:
        return
    provider = hepaid()
    reference = intent.provider_reference
    wallet = intent.provider_wallet_reference
    destination = intent.destination_snapshot
    code = wallet or f'{destination["bank_code"]}:{destination["account_number"]}'
    if dispatch and intent.status == "queued":
        if provider.available_ngn() < intent.amount_kobo + intent.fee_kobo:
            raise FinanceError("provider_balance_insufficient")
        name = None if wallet else provider.resolve_name(destination["bank_code"], destination["account_number"])
        intent, send = service.transfer_for_dispatch(reference, provider_recipient_code=code)
        if send and wallet:
            provider.credit_wallet(wallet, reference, intent.amount_kobo)
        elif send:
            provider.send_transfer(reference, intent.amount_kobo, destination["bank_code"],
                                   destination["account_number"], name)
    if wallet:
        row = provider.get_wallet_credit(reference)
        actual_code, status, fee = _text(row, "wallet"), "success", 0
    else:
        row = provider.get_transfer(reference)
        recipient = _object(row.get("recipient"))
        actual_code = f'{_text(recipient, "bankCode")}:{_text(recipient, "accountNumber")}'
        status = {"Succeeded": "success", "Failed": "failed", "Reversed": "reversed",
                  "Pending": "pending", "Processing": "pending"}.get(row.get("status"), "unknown")
        # HePaid documents a definitively failed transfer returning both principal and fee.
        fee = 0 if status == "failed" else _integer(row, "fee")
    if actual_code != code:
        raise FinanceError("transfer_recipient_mismatch")
    result = service.apply_transfer_status(reference, status=status, currency="NGN", amount_kobo=_integer(row, "amount", 1),
                                           fee_kobo=fee, provider_recipient_code=actual_code)
    if result.status not in {"settled", "failed", "reversed"}:
        raise FinanceError("transfer_confirmation_pending")


def request_transfer_reconciliation(db, reference):
    """Record an operator redrive that can only verify a previously submitted transfer."""
    with db.session.begin() as session:
        intent = session.scalar(select(TransferIntent).where(
            TransferIntent.provider_reference == reference,
        ).with_for_update())
        if intent is None or not intent.provider_recipient_code or intent.status not in {
            "submitted", "pending", "unknown", "reconciliation",
        }:
            raise FinanceError("transfer_not_eligible_for_reconciliation")
        jobs = list(session.scalars(select(Job).where(
            Job.kind == "transfer_verify", Job.reference.startswith(f"{reference}:", autoescape=True),
        )))
        if any(job.status in {"queued", "leased"} for job in jobs):
            return
        enqueue_job(session, "transfer_verify", f"{reference}:{len(jobs) + 1}", {"transfer_reference": reference})


def request_event_reconciliation(db, event_id):
    """Recheck a failed, signature-verified inbox event without creating any provider payments."""
    with db.session.begin() as session:
        event = session.get(ProviderEvent, event_id)
        if event is None:
            raise FinanceError("provider_event_not_found")
        source = session.scalar(select(Job).where(
            Job.kind == "provider_event", Job.reference == str(event_id),
        ).with_for_update())
        if source is None or source.status != "failed":
            raise FinanceError("provider_event_not_eligible_for_reconciliation")
        jobs = list(session.scalars(select(Job).where(
            Job.kind == "provider_event_verify", Job.reference.startswith(f"{event_id}:"),
        )))
        if any(job.status in {"queued", "leased", "done"} for job in jobs):
            return
        enqueue_job(session, "provider_event_verify", f"{event_id}:{len(jobs) + 1}", {"event_id": str(event_id)})


def _provider_event(db, event_id):
    with db.session() as session:
        event = session.get(ProviderEvent, event_id)
    if event.provider == "hepaid":
        if event.event_type.startswith("transfer."):
            _transfer(db, event.provider_reference, dispatch=False)
        else:
            _hepaid_funding_event(db, event)
        return
    if event.provider == "paystack":
        if event.event_type.startswith("transfer."):
            _transfer(db, event.provider_reference, dispatch=False)
            return
        provider = paystack()
        if event.event_type == "refund.processed":
            refunds = provider.verify_refunds(event.provider_reference, event.payload["refund_reference"])
            finance(db).record_pay_in_refunds(
                provider="paystack", provider_reference=event.provider_reference, currency="NGN",
                refunds=[(refund.reference, refund.amount, refund.refunded_at) for refund in refunds],
            )
            return
        received = provider.verify_deposit(event.provider_reference)
        if received.amount != event.payload["amount"]:
            raise FinanceError("deposit_details_mismatch")
        with db.session() as session:
            account = session.scalar(select(CollectionAccount).where(
                CollectionAccount.provider == "paystack", CollectionAccount.account_number == received.account_number,
                CollectionAccount.provider_customer_code == received.customer_code,
            ))
        if account is None:
            raise FinanceError("deposit_account_mismatch")
        if not provider.deposit_funds_available(received):
            raise FinanceError("deposit_funding_unconfirmed")
        finance(db).record_pay_in(
            provider="paystack", provider_account_id=account.provider_account_id,
            provider_reference=received.reference, amount_kobo=received.amount, currency="NGN",
            fee_kobo=received.fees, received_at=received.paid_at,
        )
        return
    status = dojah().verify_status(event.provider_reference).status
    if status == "pending":
        raise FinanceError("kyc_confirmation_pending")
    with db.session.begin() as session:
        check = session.scalar(select(KycCheck).where(KycCheck.reference == event.provider_reference))
        if check is None:
            raise FinanceError("kyc_check_not_found")
        user = session.scalar(select(User).where(User.id == check.user_id).with_for_update())
        if check.status != "pending" or user.kyc_status != "pending":
            return
        check.status = user.kyc_status = status
        user.kyc_tier = "sandbox_verified" if status == "verified" else None
        notify(session, user.id, f"kyc:{check.id}:{status}", f"kyc_{status}")
        if status == "verified":
            rearm_auto_cycles(session, user.id, trigger_reference=f"kyc:{check.id}")


def _hepaid_funding_event(db, event):
    provider = hepaid()
    row = provider.verified_transaction(event.provider_reference)
    if event.event_type == "refund.succeeded":
        refund_id = event.payload["refund_id"]
        refund = _object(provider.call("GET", f"/refunds/{provider.reference(refund_id)}"))
        if (refund.get("id") != refund_id or refund.get("transactionId") != row.get("id")
                or refund.get("mode") != "Test" or refund.get("currency") != "NGN"
                or refund.get("status") != "Succeeded"):
            raise FinanceError("refund_confirmation_pending")
        finance(db).record_pay_in_refund(
            provider="hepaid", provider_reference=event.provider_reference, provider_refund_reference=refund_id,
            amount_kobo=_integer(refund, "amount", 1), currency="NGN",
            refunded_at=datetime.fromisoformat(_text(refund, "completedAt")),
        )
        return
    account_id = _text(row, "virtualAccountId")
    amount = _integer(row, "amountPaid", 1)
    if (row.get("status") != "Succeeded" or row.get("amountRefunded") != 0
            or event.payload != {"account_id": account_id, "amount": amount}
            or row.get("feeBearer") not in {"Organization", "Customer"}):
        raise FinanceError("deposit_details_mismatch")
    amount_paid = _integer(row, "amount", 1)
    fee = _integer(row, "fee")
    if row["feeBearer"] == "Customer":
        if amount != amount_paid + fee:
            raise FinanceError("deposit_details_mismatch")
        fee = 0
    if row["feeBearer"] == "Organization" and amount != amount_paid:
        raise FinanceError("deposit_details_mismatch")
    if fee >= amount_paid or provider.available_ngn() < amount_paid - fee:
        raise FinanceError("deposit_funding_unconfirmed")
    finance(db).record_pay_in(
        provider="hepaid", provider_account_id=account_id, provider_reference=event.provider_reference,
        amount_kobo=amount_paid, fee_kobo=fee, currency="NGN",
        received_at=datetime.fromisoformat(_text(row, "paidAt")),
    )

def drain(db, limit=1):
    jobs = claim_jobs(db, limit=limit, lease_seconds=120)
    for job in jobs:
        code = None
        delay = None
        try:
            if job.kind == "provider_event":
                _provider_event(db, UUID(job.reference))
            elif job.kind == "provider_event_verify":
                _provider_event(db, UUID(job.payload["event_id"]))
            elif job.kind == "transfer":
                _transfer(db, job.reference, dispatch=True)
            elif job.kind == "transfer_verify":
                _transfer(db, job.payload["transfer_reference"], dispatch=False)
            elif job.kind == "notify":
                _notify(db, job)
            elif job.kind == "auto_execute":
                finance(db).execute(UUID(job.payload["user_id"]), cycle_id=UUID(job.payload["cycle_id"]), automatic=True)
            else:
                raise FinanceError("unknown_job_kind")
        except FinanceError as error:
            if error.code not in {"cycle_already_executed", "already_executed"}:
                code = error.code
        except ProviderError:
            code = "provider_unavailable_or_unknown"
        if code and job.attempts < 16:
            delay = min(3600, 15 * 2 ** (job.attempts - 1))
        finish_job(db, job.id, job.lease_token, retry_after_seconds=delay, error_code=code)
    return len(jobs)
