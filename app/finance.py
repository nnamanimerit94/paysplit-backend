"""Transactional financial state and durable work for already verified provider events."""

from calendar import monthrange
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
import hmac
import json
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .db import Database
from .models import (
    Beneficiary, CollectionAccount, Execution, IdempotencyRequest, Job, Journal,
    PayCycle, PayIn, PayInRefund, ProviderEvent, SplitRule, TransferIntent, TransferTransition,
    User, Wallet,
)

LAGOS = ZoneInfo("Africa/Lagos")
MAX_KOBO = 2**63 - 1
FINAL_TRANSFERS = {"settled", "failed", "reversed"}


class FinanceError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _valid_amount(amount: int, minimum: int = 1) -> bool:
    return type(amount) is int and minimum <= amount <= MAX_KOBO


def _add_money(left: int, right: int) -> int:
    total = left + right
    if not _valid_amount(total, minimum=0):
        raise FinanceError("amount_out_of_range")
    return total


def _month_for(payday: int, received_at: datetime) -> date:
    """Return the month containing the payday that opens the income window."""
    local = received_at.astimezone(LAGOS).date()
    cutoff = min(payday, monthrange(local.year, local.month)[1])
    first = local.replace(day=1)
    if local.day < cutoff:
        return (first - timedelta(days=1)).replace(day=1)
    return first


def allocate(eligible_kobo: int, rules: Sequence[SplitRule], *, allow_skips: bool = False) -> list[int]:
    if not _valid_amount(eligible_kobo):
        raise FinanceError("insufficient_funds")
    if not rules:
        raise FinanceError("no_active_rules")
    amounts = []
    total_bps = 0
    for rule in rules:
        if rule.kind == "fixed" and _valid_amount(rule.amount_kobo):
            amounts.append(rule.amount_kobo)
        elif rule.kind == "percentage" and type(rule.percentage_bps) is int and 1 <= rule.percentage_bps <= 10_000:
            total_bps += rule.percentage_bps
            amounts.append(eligible_kobo * rule.percentage_bps // 10_000)
        else:
            raise FinanceError("invalid_rule")
    if total_bps > 10_000:
        raise FinanceError("invalid_rule_total")
    if not allow_skips and sum(amounts) > eligible_kobo:
        raise FinanceError("insufficient_funds")
    if not allow_skips and not any(amounts):
        raise FinanceError("nothing_to_allocate")
    return amounts


def _insert_once(session: Session, model, values: dict, conflict_columns: list[str]):
    insert = pg_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
    statement = insert(model).values(**values).on_conflict_do_nothing(index_elements=conflict_columns)
    return session.scalar(statement.returning(model.id))


def enqueue_job(session: Session, kind: str, reference: str, payload: dict | None = None) -> None:
    _insert_once(session, Job, {"kind": kind, "reference": reference, "payload": payload or {}}, [
        "kind", "reference",
    ])


def _enqueue_auto_cycle(session: Session, cycle: PayCycle, reference: str) -> None:
    enqueue_job(session, "auto_execute", reference, {
        "user_id": str(cycle.user_id), "cycle_id": str(cycle.id),
    })


def rearm_auto_cycles(session: Session, user_id: UUID, *, trigger_reference: str) -> None:
    """Give open cycles another bounded attempt after a prerequisite changes.

    Call in the same transaction as the change while holding the user's row lock.
    A new trigger creates fresh work even if a prior worker still owns its lease.
    """
    active_rule = select(SplitRule.id).where(
        SplitRule.user_id == user_id, SplitRule.archived_at.is_(None), SplitRule.status == "active",
    ).exists()
    conflicting_execution = select(Execution.id).where(
        Execution.user_id == user_id, Execution.status.in_(("pending", "reconciliation")),
    ).exists()
    active_account = select(CollectionAccount.id).where(
        CollectionAccount.user_id == user_id, CollectionAccount.status == "active",
    ).exists()
    cycles = session.scalars(select(PayCycle).join(User, User.id == PayCycle.user_id).where(
        PayCycle.user_id == user_id, User.kyc_status == "verified",
        PayCycle.executed_at.is_(None), PayCycle.income_kobo >= func.coalesce(PayCycle.expected_salary_kobo, 1),
        active_rule, ~conflicting_execution, active_account,
    ).order_by(PayCycle.period))
    for cycle in cycles:
        _enqueue_auto_cycle(session, cycle, f"rearm:{trigger_reference}:{cycle.id}")


def record_provider_event(
    db: Database, *, provider: str, event_key: str, event_type: str,
    provider_reference: str, payload: dict, enqueue_processing: bool = True,
) -> ProviderEvent:
    # Caller verifies signature and passes an allowlisted payload without identity or credentials.
    with db.session.begin() as session:
        _insert_once(session, ProviderEvent, {
            "provider": provider, "event_key": event_key, "event_type": event_type,
            "provider_reference": provider_reference, "payload": payload,
        }, ["provider", "event_key"])
        event = session.scalar(select(ProviderEvent).where(
            ProviderEvent.provider == provider, ProviderEvent.event_key == event_key
        ))
        if enqueue_processing:
            enqueue_job(session, "provider_event", str(event.id))
        return event


def claim_jobs(
    db: Database, kinds: Sequence[str] | None = None, limit: int = 10, lease_seconds: int = 60,
) -> list[Job]:
    if not 1 <= limit <= 100 or not 1 <= lease_seconds <= 3600:
        raise ValueError("invalid claim bounds")
    now = datetime.now(UTC)
    with db.session.begin() as session:
        query = select(Job).where(
            or_(
                (Job.status == "queued") & (Job.run_after <= now),
                (Job.status == "leased") & (Job.lease_until <= now),
            )
        ).order_by(Job.run_after, Job.id).limit(limit).with_for_update(skip_locked=True)
        if kinds is not None:
            query = query.where(Job.kind.in_(kinds))
        jobs = list(session.scalars(query))
        for job in jobs:
            job.status = "leased"
            job.attempts += 1
            job.lease_token = uuid4()
            job.lease_until = now + timedelta(seconds=lease_seconds)
        return jobs


def finish_job(
    db: Database, job_id: UUID, lease_token: UUID, *, retry_after_seconds: int | None = None,
    error_code: str | None = None,
) -> bool:
    now = datetime.now(UTC)
    with db.session.begin() as session:
        job = session.scalar(select(Job).where(
            Job.id == job_id, Job.status == "leased", Job.lease_token == lease_token,
            Job.lease_until > now,
        ).with_for_update())
        if job is None:
            return False
        job.error_code = error_code
        job.lease_until = job.lease_token = None
        if retry_after_seconds is None:
            job.status = "failed" if error_code else "done"
        else:
            job.status = "queued"
            job.run_after = now + timedelta(seconds=max(1, min(3600, retry_after_seconds)))
        return True


def _post(
    session: Session, user_id: UUID, reference: str, kind: str, debit: str, credit: str,
    amount: int, *, reverses_id: UUID | None = None,
) -> None:
    if amount:
        session.add(Journal(
            user_id=user_id, event_key=reference, kind=kind, debit_account=debit,
            credit_account=credit, amount_kobo=amount, reverses_id=reverses_id,
        ))


def _transition(session: Session, intent: TransferIntent, state: str, reason: str | None = None) -> None:
    intent.status = state
    intent.failure_code = reason
    session.add(TransferTransition(transfer_id=intent.id, status=state, reason=reason))


def wallet_balance_kobo(session: Session, user_id: UUID, wallet_id: UUID) -> int:
    wallet_account = f"wallet:{wallet_id}"
    total = session.scalar(select(func.sum(case(
        (Journal.credit_account == wallet_account, Journal.amount_kobo),
        else_=-Journal.amount_kobo,
    ))).where(
        Journal.user_id == user_id,
        or_(Journal.credit_account == wallet_account, Journal.debit_account == wallet_account),
    ))
    return int(total or 0)


def execution_receipt_totals(
    session: Session, execution: Execution, intents: Sequence[TransferIntent],
) -> dict[str, int]:
    movement_keys = [f"reserve:{execution.id}"]
    for intent in intents:
        if intent.execution_id == execution.id and intent.user_id == execution.user_id:
            movement_keys.extend(
                f"{prefix}:{intent.id}" for prefix in ("settle", "savings", "fee", "release", "reverse")
            )
    posted = dict(session.execute(select(Journal.kind, func.sum(Journal.amount_kobo)).where(
        Journal.user_id == execution.user_id, Journal.event_key.in_(movement_keys),
    ).group_by(Journal.kind)).all())
    reserve = int(posted.get("reserve", 0))
    savings = int(posted.get("savings", 0))
    payouts = int(posted.get("settlement", 0))
    fees = int(posted.get("provider_fee", 0))
    released = int(posted.get("release", 0))
    reversed_principal = int(posted.get("reversal", 0))
    return {
        "reserved_kobo": reserve - savings - payouts - fees - released,
        "settled_wallet_kobo": savings,
        "settled_beneficiary_kobo": payouts - reversed_principal,
        "charged_fee_kobo": fees,
        "released_reserve_kobo": released,
        "reversed_principal_kobo": reversed_principal,
        "residual_after_execution_postings_kobo": execution.residual_kobo + released + reversed_principal,
    }


class FinanceService:
    def __init__(
        self, db: Database, tier_limits: Mapping[str, int], transfer_fee_kobo: int | None = None,
        *, provider_backed_savings: bool = False, preview_secret: str = "",
    ):
        if any(not _valid_amount(limit) for limit in tier_limits.values()):
            raise ValueError("tier limits must be positive amounts in kobo")
        if transfer_fee_kobo is not None and not _valid_amount(transfer_fee_kobo, minimum=0):
            raise ValueError("fee reserve must be a nonnegative amount in kobo")
        self.db = db
        self.tier_limits = dict(tier_limits)
        self.transfer_fee_kobo = transfer_fee_kobo
        self.provider_backed_savings = provider_backed_savings
        self.preview_secret = preview_secret

    @staticmethod
    def _lock_user(session: Session, user_id: UUID) -> User:
        user = session.scalar(select(User).where(User.id == user_id).with_for_update())
        if user is None:
            raise FinanceError("user_not_found")
        return user

    @staticmethod
    def _account(session: Session, user_id: UUID, *, allow_frozen: bool = False) -> CollectionAccount:
        account = session.scalar(select(CollectionAccount).where(
            CollectionAccount.user_id == user_id,
        ).with_for_update())
        if account is not None and account.status == "frozen":
            if allow_frozen:
                return account
            raise FinanceError("collection_account_frozen")
        if account is None or account.status != "active":
            raise FinanceError("collection_account_unavailable")
        return account

    def _limit(self, user: User) -> int:
        if user.kyc_status != "verified":
            raise FinanceError("kyc_required")
        limit = self.tier_limits.get(user.kyc_tier)
        if limit is None:
            raise FinanceError("kyc_tier_limit_unconfigured")
        return limit

    def configure_cycle(self, user_id: UUID, payday: int, expected_salary_kobo: int | None = None) -> User:
        if (
            type(payday) is not int or not 1 <= payday <= 31
            or (expected_salary_kobo is not None and not _valid_amount(expected_salary_kobo))
        ):
            raise FinanceError("invalid_cycle_configuration")
        with self.db.session.begin() as session:
            user = self._lock_user(session, user_id)
            user.payday = payday
            user.expected_salary_kobo = expected_salary_kobo
            # A first configuration enables pending cycles credited before onboarding completed.
            cycles = session.scalars(select(PayCycle).where(
                PayCycle.user_id == user_id, PayCycle.executed_at.is_(None),
                PayCycle.expected_salary_kobo.is_(None),
            )).all()
            for cycle in cycles:
                cycle.expected_salary_kobo = expected_salary_kobo
                if cycle.income_kobo >= (expected_salary_kobo or 1):
                    _enqueue_auto_cycle(session, cycle, f"config:{cycle.id}")
            return user

    def record_pay_in(
        self, *, provider: str, provider_account_id: str, provider_reference: str,
        amount_kobo: int, currency: str, received_at: datetime, fee_kobo: int = 0,
    ) -> PayIn:
        """Book a verified and available provider credit, net of collection-borne fees."""
        if (
            currency != "NGN" or not _valid_amount(amount_kobo)
            or not _valid_amount(fee_kobo, minimum=0) or fee_kobo >= amount_kobo
            or received_at.utcoffset() is None
        ):
            raise FinanceError("invalid_pay_in")
        received_at = received_at.astimezone(UTC)
        with self.db.session.begin() as session:
            user_id = session.scalar(select(CollectionAccount.user_id).where(
                CollectionAccount.provider == provider,
                CollectionAccount.provider_account_id == provider_account_id,
            ))
            if user_id is None:
                raise FinanceError("collection_account_unavailable")
            user = self._lock_user(session, user_id)
            account = self._account(session, user_id, allow_frozen=True)
            if account.provider != provider or account.provider_account_id != provider_account_id:
                raise FinanceError("collection_account_unavailable")
            pay_in_id = _insert_once(session, PayIn, {
                "user_id": user_id, "collection_account_id": account.id,
                "provider": provider, "provider_reference": provider_reference,
                "amount_kobo": amount_kobo, "fee_kobo": fee_kobo,
                "currency": currency, "received_at": received_at,
            }, ["provider", "provider_reference"])
            if pay_in_id is None:
                existing = session.scalar(select(PayIn).where(
                    PayIn.provider == provider, PayIn.provider_reference == provider_reference,
                ))
                if (
                    existing.collection_account_id != account.id or existing.amount_kobo != amount_kobo
                    or existing.fee_kobo != fee_kobo
                ):
                    raise FinanceError("pay_in_reference_conflict")
                return existing
            pay_in = session.get(PayIn, pay_in_id)

            period = _month_for(user.payday, received_at)
            current = session.scalar(select(PayCycle).where(
                PayCycle.user_id == user_id, PayCycle.period == period,
            ))
            cycle = None
            if current is None or current.executed_at is None:
                # A partially funded earlier cycle gets a late deposit in full. Attribution is immutable.
                cycle = session.scalar(select(PayCycle).where(
                    PayCycle.user_id == user_id, PayCycle.period < period,
                    PayCycle.executed_at.is_(None), PayCycle.income_kobo > 0,
                    PayCycle.income_kobo < PayCycle.expected_salary_kobo,
                ).order_by(PayCycle.period).limit(1))
                if cycle is None:
                    cycle = current
                if cycle is None:
                    cycle = PayCycle(user_id=user_id, period=period, expected_salary_kobo=user.expected_salary_kobo)
                    session.add(cycle)
                    session.flush()

            pay_in.cycle_id = cycle.id if cycle else None
            account.available_kobo = _add_money(account.available_kobo, amount_kobo - fee_kobo)
            _post(session, user_id, f"payin:{pay_in.id}", "pay_in", "provider_cash", "available", amount_kobo)
            _post(session, user_id, f"payin_fee:{pay_in.id}", "pay_in_fee", "available", "provider_cash", fee_kobo)
            enqueue_job(session, "notify", f"payin:{pay_in.id}:salary_received", {
                "user_id": str(user_id), "event": "salary_received", "pay_in_id": str(pay_in.id),
            })
            if cycle:
                cycle.income_kobo = _add_money(cycle.income_kobo, amount_kobo)
                active_rule = select(SplitRule.id).where(
                    SplitRule.user_id == user_id, SplitRule.archived_at.is_(None), SplitRule.status == "active",
                ).limit(1)
                if (
                    account.status == "active" and user.kyc_status == "verified"
                    and cycle.income_kobo >= (cycle.expected_salary_kobo or 1)
                    and session.scalar(active_rule) is not None
                ):
                    _enqueue_auto_cycle(session, cycle, f"payin:{pay_in.id}")
            return pay_in

    def record_pay_in_refund(
        self, *, provider: str, provider_reference: str, provider_refund_reference: str,
        amount_kobo: int, currency: str, refunded_at: datetime,
    ) -> PayInRefund:
        """Post one independently verified inbound refund."""
        return self.record_pay_in_refunds(
            provider=provider, provider_reference=provider_reference, currency=currency,
            refunds=[(provider_refund_reference, amount_kobo, refunded_at)],
        )[0]

    def record_pay_in_refunds(
        self, *, provider: str, provider_reference: str, currency: str,
        refunds: Sequence[tuple[str, int, datetime]],
    ) -> list[PayInRefund]:
        """Post all observed refunds under one user lock and one database commit."""
        normalized = []
        for provider_refund_reference, amount_kobo, refunded_at in refunds:
            if (
                currency != "NGN" or not _valid_amount(amount_kobo)
                or not isinstance(provider_refund_reference, str)
                or not 1 <= len(provider_refund_reference) <= 120
                or not isinstance(refunded_at, datetime) or refunded_at.utcoffset() is None
            ):
                raise FinanceError("invalid_pay_in_refund")
            refunded_at = refunded_at.astimezone(UTC)
            normalized.append((provider_refund_reference, amount_kobo, refunded_at))
        with self.db.session.begin() as session:
            pay_in = session.scalar(select(PayIn).where(
                PayIn.provider == provider, PayIn.provider_reference == provider_reference,
            ))
            if pay_in is None:
                raise FinanceError("pay_in_not_found")
            self._lock_user(session, pay_in.user_id)
            account = self._account(session, pay_in.user_id, allow_frozen=True)
            results = []
            for reference, amount, refunded_at in normalized:
                results.append(self._post_pay_in_refund(session, pay_in, account, reference, amount, refunded_at))
            return results

    def _post_pay_in_refund(
        self, session: Session, pay_in: PayIn, account: CollectionAccount, provider_refund_reference: str,
        amount_kobo: int, refunded_at: datetime,
    ) -> PayInRefund:
        provider = pay_in.provider
        currency = pay_in.currency
        existing_query = select(PayInRefund).where(
            PayInRefund.provider == provider,
            PayInRefund.provider_refund_reference == provider_refund_reference,
        )
        existing = session.scalar(existing_query)
        if existing is not None:
            return self._check_refund_replay(existing, pay_in, amount_kobo, refunded_at)
        refunded_before = int(session.scalar(select(func.sum(PayInRefund.amount_kobo)).where(
            PayInRefund.pay_in_id == pay_in.id,
        )) or 0)
        if amount_kobo > pay_in.amount_kobo - refunded_before:
            raise FinanceError("pay_in_refund_exceeds_original")

        cycle = session.get(PayCycle, pay_in.cycle_id) if pay_in.cycle_id else None
        committed = cycle is not None and cycle.executed_at is not None
        source_net = max(0, pay_in.amount_kobo - pay_in.fee_kobo - refunded_before)
        debit = 0 if committed else min(amount_kobo, account.available_kobo, source_net)
        refund_id = _insert_once(session, PayInRefund, {
            "user_id": pay_in.user_id, "pay_in_id": pay_in.id, "provider": provider,
            "provider_refund_reference": provider_refund_reference, "amount_kobo": amount_kobo,
            "available_debit_kobo": debit, "currency": currency, "refunded_at": refunded_at,
        }, ["provider", "provider_refund_reference"])
        if refund_id is None:
            return self._check_refund_replay(session.scalar(existing_query), pay_in, amount_kobo, refunded_at)
        refund = session.get(PayInRefund, refund_id)
        account.available_kobo -= debit
        if refund.unreconciled_kobo:
            account.status = "frozen"
        if cycle is not None and not committed:
            cycle.income_kobo -= amount_kobo
        _post(
            session, pay_in.user_id, f"refund:{refund_id}:available", "pay_in_refund",
            "available", "provider_cash", debit,
        )
        _post(
            session, pay_in.user_id, f"refund:{refund_id}:unreconciled", "refund_reconciliation",
            "refund_reconciliation", "provider_cash", refund.unreconciled_kobo,
        )
        return refund

    @staticmethod
    def _check_refund_replay(
        existing: PayInRefund, pay_in: PayIn, amount_kobo: int, refunded_at: datetime,
    ) -> PayInRefund:
        existing_time = existing.refunded_at
        if existing_time.tzinfo is None:
            existing_time = existing_time.replace(tzinfo=UTC)
        if existing.pay_in_id != pay_in.id or existing.amount_kobo != amount_kobo or existing_time != refunded_at:
            raise FinanceError("pay_in_refund_reference_conflict")
        return existing

    def execute(
        self, user_id: UUID, *, cycle_id: UUID | None = None, idempotency_key: str | None = None,
        automatic: bool = False, preview_confirmation: str | None = None, require_preview: bool = False,
    ) -> Execution:
        if idempotency_key is not None and not 1 <= len(idempotency_key) <= 120:
            raise FinanceError("invalid_idempotency_key")
        fingerprint = sha256(str(cycle_id or "applicable").encode()).hexdigest()
        if preview_confirmation is not None:
            fingerprint = sha256(f"{fingerprint}:{preview_confirmation}".encode()).hexdigest()
        resolved_cycle_id = None
        try:
            with self.db.session.begin() as session:
                user = self._lock_user(session, user_id)
                if idempotency_key:
                    request = session.scalar(select(IdempotencyRequest).where(
                        IdempotencyRequest.user_id == user_id,
                        IdempotencyRequest.request_key == idempotency_key,
                    ))
                    if request:
                        if request.fingerprint != fingerprint:
                            raise FinanceError("idempotency_conflict")
                        return session.get(Execution, request.execution_id)
                if require_preview and preview_confirmation is None:
                    raise FinanceError("split_preview_required")
                cycle = self._select_cycle(session, user_id, cycle_id)
                resolved_cycle_id = cycle.id
                result = self._execute_locked(session, user, cycle, automatic, preview_confirmation)
                if idempotency_key:
                    session.add(IdempotencyRequest(
                        user_id=user_id, request_key=idempotency_key, fingerprint=fingerprint,
                        execution_id=result.id,
                    ))
                return result
        except FinanceError as exc:
            if exc.code in {"insufficient_funds", "nothing_to_allocate"} and resolved_cycle_id is not None:
                with self.db.session.begin() as session:
                    enqueue_job(session, "notify", f"{resolved_cycle_id}:insufficient_funds", {
                        "user_id": str(user_id), "event": "insufficient_funds",
                        "cycle_id": str(resolved_cycle_id),
                    })
            raise

    @staticmethod
    def _select_cycle(session: Session, user_id: UUID, cycle_id: UUID | None) -> PayCycle:
        query = select(PayCycle).where(PayCycle.user_id == user_id)
        if cycle_id is None:
            query = query.where(
                PayCycle.executed_at.is_(None), PayCycle.income_kobo > 0,
            ).order_by(PayCycle.period).limit(1)
        else:
            query = query.where(PayCycle.id == cycle_id)
        cycle = session.scalar(query)
        if cycle is None:
            raise FinanceError("cycle_not_found")
        return cycle

    def _execute_locked(
        self, session: Session, user: User, cycle: PayCycle, automatic: bool, preview_confirmation: str | None,
    ) -> Execution:
        existing = session.scalar(select(Execution).where(
            Execution.user_id == user.id, Execution.cycle_id == cycle.id,
        ))
        if existing:
            if automatic:
                return existing
            raise FinanceError("cycle_already_executed")
        limit = self._limit(user)
        if automatic and cycle.income_kobo < (cycle.expected_salary_kobo or 1):
            raise FinanceError("salary_threshold_pending")
        conflicting = session.scalar(select(Execution.id).where(
            Execution.user_id == user.id, Execution.status.in_(("pending", "reconciliation")),
        ).limit(1))
        if conflicting:
            raise FinanceError("execution_in_progress")
        account = self._account(session, user.id)
        plan = self._plan_execution(session, user, cycle, account, limit)
        intents, snapshot, reserve, allocated, residual, _ = plan
        if preview_confirmation is not None:
            deadline, _, signature = preview_confirmation.partition(".")
            if (not deadline.isascii() or not deadline.isdecimal() or len(deadline) > 12
                    or int(deadline) <= int(datetime.now(UTC).timestamp())
                    or not hmac.compare_digest(signature.encode(), self._preview_signature(
                        user, cycle, account, limit, plan, int(deadline)
                    ).encode())):
                raise FinanceError("split_preview_stale")
        execution = Execution(
            id=uuid4(), user_id=user.id, cycle_id=cycle.id, status="pending",
            trigger="automatic" if automatic else "manual",
            allocated_kobo=allocated, residual_kobo=residual, rule_snapshot=snapshot,
        )
        session.add(execution)
        session.flush()
        cycle.executed_at = datetime.now(UTC)
        account.available_kobo -= reserve
        account.reserved_kobo = _add_money(account.reserved_kobo, reserve)
        _post(session, user.id, f"reserve:{execution.id}", "reserve", "available", "reserved", reserve)
        for intent_id, kind, destination_id, destination, amount, fee in intents:
            self._create_intent(session, execution, account, intent_id, kind, destination_id, destination, amount, fee)
        if any(row["skip_reason"] == "insufficient_funds" for row in snapshot):
            enqueue_job(session, "notify", f"{cycle.id}:insufficient_funds", {
                "user_id": str(user.id), "event": "insufficient_funds", "cycle_id": str(cycle.id),
            })
        self._update_execution(session, execution)
        return execution

    def preview_execution(self, user_id: UUID, cycle_id: UUID | None = None) -> dict:
        """Estimate from current authorized state without reserving funds."""
        with self.db.session.begin() as session:
            user = self._lock_user(session, user_id)
            limit = self._limit(user)
            cycle = self._select_cycle(session, user_id, cycle_id)
            if cycle.executed_at is not None:
                raise FinanceError("cycle_already_executed")
            account = self._account(session, user_id)
            plan = self._plan_execution(session, user, cycle, account, limit)
            _, snapshot, reserve, allocated, residual, destinations = plan
            deadline = int((datetime.now(UTC) + timedelta(minutes=10)).timestamp())
            signature = self._preview_signature(user, cycle, account, limit, plan, deadline)
            for row, destination in zip(snapshot, destinations, strict=True):
                row["transfer_intent_id"] = None
                row["destination"] = {"name": destination["name"]}
                if row["destination_kind"] == "beneficiary":
                    row["destination"].update(
                        bank_code=destination["bank_code"],
                        account_last_four=destination["account_number"][-4:],
                    )
            return {"cycle_id": cycle.id, "rules": snapshot, "allocation_kobo": allocated,
                    "reserve_kobo": reserve, "residual_kobo": residual,
                    "preview_confirmation": f"{deadline}.{signature}"}

    def _preview_signature(self, user, cycle, account, limit, plan, deadline):
        if len(self.preview_secret) < 32:
            raise FinanceError("split_preview_unconfigured")
        _, rows, reserve, allocated, residual, destinations = plan
        state = {
            "owner": str(user.id), "cycle": str(cycle.id), "income": cycle.income_kobo,
            "account": str(account.id), "provider": account.provider, "currency": account.currency,
            "available": account.available_kobo, "reserved": account.reserved_kobo,
            "tier": user.kyc_tier, "limit": limit, "expected_salary": cycle.expected_salary_kobo,
            "beneficiary_fee": self.transfer_fee_kobo,
            "reserve": reserve, "allocated": allocated, "residual": residual, "destinations": destinations,
            "deadline": deadline,
            "rules": [{key: value for key, value in row.items() if key != "transfer_intent_id"} for row in rows],
        }
        encoded = json.dumps(state, sort_keys=True, separators=(",", ":")).encode()
        return hmac.digest(self.preview_secret.encode(), b"paysplit-preview-v1\0" + encoded, "sha256").hex()

    def _plan_execution(self, session, user, cycle, account, limit):
        rules = list(session.scalars(select(SplitRule).where(
            SplitRule.user_id == user.id, SplitRule.archived_at.is_(None), SplitRule.status == "active",
        ).order_by(SplitRule.priority, SplitRule.created_at, SplitRule.id)))
        amounts = allocate(cycle.income_kobo, rules, allow_skips=True)
        pay_in_fees = session.scalar(select(func.sum(PayIn.fee_kobo)).where(PayIn.cycle_id == cycle.id))
        eligible_available = max(0, cycle.income_kobo - int(pay_in_fees or 0))
        remaining = min(account.available_kobo, eligible_available)
        intents = []
        snapshot = []
        destinations = []
        reserve = allocated = 0
        for rule, amount in zip(rules, amounts, strict=True):
            details = self._destination(session, rule, account.provider)
            kind, destination_id, destination = details
            destinations.append(destination)
            if amount and kind == "beneficiary" and self.transfer_fee_kobo is None:
                raise FinanceError("transfer_fee_unconfigured")
            fee = (self.transfer_fee_kobo or 0) if kind == "beneficiary" else 0
            skip_reason = None
            if not amount:
                skip_reason = "rounded_to_zero"
            elif amount + fee > remaining:
                skip_reason = "insufficient_funds"
            intent_id = uuid4() if skip_reason is None else None
            snapshot.append({
                "rule_id": str(rule.id), "name": rule.name, "kind": rule.kind,
                "fixed_kobo": rule.amount_kobo, "percentage_bps": rule.percentage_bps,
                "priority": rule.priority, "requested_kobo": amount, "available_kobo": remaining,
                "allocation_kobo": amount if intent_id else 0, "destination_kind": kind,
                "fee_reserve_kobo": fee if intent_id else 0,
                "destination_id": str(destination_id), "status": "selected" if intent_id else "skipped",
                "skip_reason": skip_reason, "transfer_intent_id": str(intent_id) if intent_id else None,
            })
            if intent_id:
                intents.append((intent_id, kind, destination_id, destination, amount, fee))
                remaining -= amount + fee
                reserve += amount + fee
                allocated += amount
        if reserve > limit:
            raise FinanceError("kyc_tier_limit_exceeded")
        return intents, snapshot, reserve, allocated, remaining, destinations

    def _destination(self, session: Session, rule: SplitRule, provider: str) -> tuple[str, UUID, dict]:
        if rule.wallet_id is not None:
            row = session.get(Wallet, rule.wallet_id)
            if row is None or row.user_id != rule.user_id or row.archived_at is not None:
                raise FinanceError("rule_destination_unavailable")
            destination = {"name": row.name}
            if provider == "hepaid" and self.provider_backed_savings:
                if not row.provider_wallet_reference:
                    raise FinanceError("provider_wallet_unavailable")
                destination["provider_wallet_reference"] = row.provider_wallet_reference
                destination["provider_recipient_code"] = row.provider_wallet_reference
            return "wallet", row.id, destination
        row = session.get(Beneficiary, rule.beneficiary_id)
        if row is None or row.user_id != rule.user_id or row.archived_at is not None:
            raise FinanceError("rule_destination_unavailable")
        return "beneficiary", row.id, {
            "name": row.name, "bank_code": row.bank_code, "account_number": row.account_number,
            "account_name": row.account_name, "narration": row.narration,
            "provider_recipient_code": row.provider_recipient_code if provider != "hepaid" else None,
        }

    def _create_intent(
        self, session: Session, execution: Execution, account: CollectionAccount, intent_id: UUID,
        kind: str, destination_id: UUID, destination: dict, amount: int, fee: int,
    ) -> None:
        intent = TransferIntent(
            id=intent_id, execution_id=execution.id, user_id=execution.user_id,
            provider_reference=f"paysplit-{uuid4().hex}", destination_kind=kind,
            provider_recipient_code=destination.get("provider_recipient_code"),
            destination_id=destination_id, destination_snapshot=destination,
            amount_kobo=amount, fee_kobo=fee,
        )
        session.add(intent)
        session.flush()
        _transition(session, intent, "queued")
        if not intent.requires_provider_confirmation:
            account.reserved_kobo -= amount
            _post(session, intent.user_id, f"savings:{intent.id}", "savings", "reserved", f"wallet:{destination_id}", amount)
            intent.actual_fee_kobo = 0
            _transition(session, intent, "settled")
        else:
            enqueue_job(session, "transfer", intent.provider_reference)

    @staticmethod
    def _update_execution(session: Session, execution: Execution) -> None:
        session.flush()
        states = set(session.scalars(select(TransferIntent.status).where(
            TransferIntent.execution_id == execution.id,
        )))
        if "reconciliation" in states:
            execution.status = "reconciliation"
        elif not states <= FINAL_TRANSFERS:
            execution.status = "pending"
        elif states == {"settled"} and not any(
            row.get("status") == "skipped" and row.get("skip_reason") != "rounded_to_zero"
            for row in execution.rule_snapshot
        ):
            execution.status = "completed"
        else:
            execution.status = "partial_failure" if "settled" in states else "failed"
        if execution.status in {"completed", "partial_failure"}:
            event = "split_completed" if execution.status == "completed" else "split_partially_completed"
            enqueue_job(session, "notify", f"execution:{execution.id}:{execution.status}", {
                "user_id": str(execution.user_id), "event": event, "execution_id": str(execution.id),
            })
        if execution.status in {"completed", "partial_failure", "failed"}:
            rearm_auto_cycles(
                session, execution.user_id, trigger_reference=f"execution:{execution.id}:{execution.status}",
            )

    @staticmethod
    def _find_transfer(session: Session, reference: str) -> TransferIntent:
        intent = session.scalar(select(TransferIntent).where(TransferIntent.provider_reference == reference))
        if intent is None:
            raise FinanceError("transfer_not_found")
        return intent

    def get_transfer(self, reference: str) -> TransferIntent:
        with self.db.session() as session:
            return self._find_transfer(session, reference)

    def transfer_for_dispatch(
        self, reference: str, *, provider_recipient_code: str | None = None,
    ) -> tuple[TransferIntent, bool]:
        """Persist the boundary before a network call. Only the first claimant may send."""
        with self.db.session.begin() as session:
            initial = self._find_transfer(session, reference)
            user = self._lock_user(session, initial.user_id)
            session.refresh(initial)
            if initial.status != "queued" or not initial.requires_provider_confirmation:
                return initial, False
            limit = self._limit(user)
            execution = session.get(Execution, initial.execution_id)
            total = session.scalar(select(func.sum(
                TransferIntent.amount_kobo + TransferIntent.fee_kobo
            )).where(TransferIntent.execution_id == execution.id))
            if total > limit:
                raise FinanceError("kyc_tier_limit_exceeded")
            self._account(session, user.id)
            if provider_recipient_code is not None:
                if initial.provider_recipient_code not in (None, provider_recipient_code):
                    raise FinanceError("recipient_reference_conflict")
                initial.provider_recipient_code = provider_recipient_code
            _transition(session, initial, "submitted")
            return initial, True

    def apply_transfer_status(
        self, reference: str, *, status: str, amount_kobo: int, currency: str,
        fee_kobo: int | None = None, failure_code: str | None = None,
        provider_recipient_code: str | None = None,
    ) -> TransferIntent:
        if status not in {"pending", "success", "failed", "reversed", "unknown"}:
            raise FinanceError("unknown_transfer_status")
        if fee_kobo is not None and not _valid_amount(fee_kobo, minimum=0):
            raise FinanceError("invalid_transfer_fee")
        with self.db.session.begin() as session:
            intent = self._find_transfer(session, reference)
            self._lock_user(session, intent.user_id)
            session.refresh(intent)
            if (
                not intent.requires_provider_confirmation or currency != "NGN"
                or not _valid_amount(amount_kobo) or amount_kobo != intent.amount_kobo
                or (intent.provider_recipient_code is not None
                    and intent.provider_recipient_code != provider_recipient_code)
            ):
                raise FinanceError("transfer_details_mismatch")
            if intent.provider_wallet_reference is not None and status == "reversed":
                raise FinanceError("wallet_credit_reversal_unverified")
            execution = session.get(Execution, intent.execution_id)
            if intent.status == "queued":
                raise FinanceError("transfer_not_submitted")
            if intent.status == "reversed" or (intent.status == "settled" and status != "reversed"):
                return intent
            if intent.status == "failed":
                if status == "success":
                    _transition(session, intent, "reconciliation", "success_after_release")
                    self._update_execution(session, execution)
                return intent
            if intent.status == "reconciliation" and intent.failure_code == "success_after_release":
                return intent
            if status in {"pending", "unknown"}:
                if intent.status != "reconciliation" and intent.status != status:
                    _transition(session, intent, status)
                return intent
            account = self._account(session, intent.user_id, allow_frozen=True)
            if intent.status == "settled":
                self._reverse_settlement(session, account, intent)
            elif fee_kobo is None:
                _transition(session, intent, "reconciliation", "provider_fee_unknown")
            elif (fee_kobo or 0) > intent.fee_kobo:
                _transition(session, intent, "reconciliation", "provider_fee_exceeds_reserve")
            else:
                self._finalize_transfer(session, account, intent, status, fee_kobo or 0, failure_code)
            self._update_execution(session, execution)
            return intent

    @staticmethod
    def _finalize_transfer(
        session: Session, account: CollectionAccount, intent: TransferIntent, status: str,
        fee: int, failure_code: str | None,
    ) -> None:
        reserve = intent.amount_kobo + intent.fee_kobo
        account.reserved_kobo -= reserve
        if status == "success":
            if intent.provider_wallet_reference is None:
                _post(
                    session, intent.user_id, f"settle:{intent.id}", "settlement",
                    "reserved", "provider_cash", intent.amount_kobo,
                )
            else:
                _post(
                    session, intent.user_id, f"savings:{intent.id}", "savings",
                    "reserved", f"wallet:{intent.destination_id}", intent.amount_kobo,
                )
            released = reserve - intent.amount_kobo - fee
            _transition(session, intent, "settled")
            if intent.destination_kind == "beneficiary":
                enqueue_job(session, "notify", f"transfer:{intent.id}:receipt", {
                    "user_id": str(intent.user_id), "event": "transfer_receipt", "transfer_id": str(intent.id),
                })
        else:
            released = reserve - fee
            _transition(session, intent, status, failure_code)
            enqueue_job(session, "notify", f"transfer:{intent.id}:{status}", {
                "user_id": str(intent.user_id), "event": "transfer_failed", "transfer_id": str(intent.id),
            })
        _post(session, intent.user_id, f"fee:{intent.id}", "provider_fee", "reserved", "provider_cash", fee)
        _post(session, intent.user_id, f"release:{intent.id}", "release", "reserved", "available", released)
        account.available_kobo = _add_money(account.available_kobo, released)
        intent.actual_fee_kobo = fee

    @staticmethod
    def _reverse_settlement(session: Session, account: CollectionAccount, intent: TransferIntent) -> None:
        settled = session.scalar(select(Journal).where(
            Journal.user_id == intent.user_id, Journal.event_key == f"settle:{intent.id}",
        ))
        _post(
            session, intent.user_id, f"reverse:{intent.id}", "reversal",
            "provider_cash", "available", intent.amount_kobo, reverses_id=settled.id,
        )
        account.available_kobo = _add_money(account.available_kobo, intent.amount_kobo)
        _transition(session, intent, "reversed")
        enqueue_job(session, "notify", f"transfer:{intent.id}:reversed", {
            "user_id": str(intent.user_id), "event": "transfer_failed", "transfer_id": str(intent.id),
        })

    def return_wallet_funds(
        self, user_id: UUID, wallet_id: UUID, amount_kobo: int, *, idempotency_key: str,
    ) -> Journal:
        """Release a settled goal allocation within the same HePaid custody balance."""
        if not _valid_amount(amount_kobo):
            raise FinanceError("invalid_wallet_return_amount")
        if not 1 <= len(idempotency_key) <= 120:
            raise FinanceError("invalid_idempotency_key")
        event_key = f"wallet_return:{sha256(idempotency_key.encode()).hexdigest()}"
        wallet_account = f"wallet:{wallet_id}"
        with self.db.session.begin() as session:
            user = self._lock_user(session, user_id)
            wallet = session.get(Wallet, wallet_id)
            if wallet is None or wallet.user_id != user_id or wallet.archived_at is not None:
                raise FinanceError("wallet_not_found")
            previous = session.scalar(select(Journal).where(
                Journal.user_id == user_id, Journal.event_key == event_key,
            ))
            if previous is not None:
                if previous.debit_account != wallet_account or previous.amount_kobo != amount_kobo:
                    raise FinanceError("idempotency_conflict")
                return previous
            self._limit(user)
            account = self._account(session, user_id)
            if account.provider != "hepaid" or wallet.provider_wallet_reference is not None:
                raise FinanceError("wallet_return_unsupported")
            if amount_kobo > wallet_balance_kobo(session, user_id, wallet_id):
                raise FinanceError("insufficient_wallet_funds")
            account.available_kobo = _add_money(account.available_kobo, amount_kobo)
            journal = Journal(
                user_id=user_id, event_key=event_key, kind="wallet_return",
                debit_account=wallet_account, credit_account="available", amount_kobo=amount_kobo,
            )
            session.add(journal)
            return journal

    def balance(self, user_id: UUID) -> dict:
        with self.db.session() as session:
            wallet_credit = Journal.credit_account.startswith("wallet:")
            wallet_debit = Journal.debit_account.startswith("wallet:")
            savings = select(func.sum(case(
                (wallet_credit, Journal.amount_kobo), else_=-Journal.amount_kobo,
            ))).where(
                Journal.user_id == user_id, or_(wallet_credit, wallet_debit),
            ).scalar_subquery()
            refund_exposure = select(func.sum(PayInRefund.amount_kobo - PayInRefund.available_debit_kobo)).where(
                PayInRefund.user_id == user_id,
            ).scalar_subquery()
            account = session.execute(select(
                CollectionAccount.available_kobo, CollectionAccount.reserved_kobo,
                CollectionAccount.status, savings, refund_exposure,
            ).where(CollectionAccount.user_id == user_id)).one_or_none()
            return {
                "available_kobo": account[0] if account else 0,
                "reserved_kobo": account[1] if account else 0,
                "status": account[2] if account else None,
                "savings_kobo": int(account[3] or 0) if account else 0,
                "refund_unreconciled_kobo": int(account[4] or 0) if account else 0,
                "currency": "NGN",
            }
