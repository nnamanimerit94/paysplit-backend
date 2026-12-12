import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError

from app.db import Base, Database
from app.finance import (
    FinanceError, FinanceService, _month_for, allocate, claim_jobs, enqueue_job, execution_receipt_totals,
    finish_job, rearm_auto_cycles, record_provider_event, wallet_balance_kobo,
)
from app.models import (
    Beneficiary, CollectionAccount, Execution, Job, Journal, PayCycle, PayIn, PayInRefund, SplitRule,
    TransferIntent, User, Wallet,
)

PAID_AT = datetime(2026, 2, 25, 12, tzinfo=UTC)


@pytest.fixture
def system():
    url = os.getenv("TEST_DATABASE_URL", "sqlite://")
    if url.startswith("sqlite"):
        db = Database(url)
        Base.metadata.create_all(db.engine)
    else:
        db = Database(url)
    with db.session.begin() as session:
        marker = uuid4().hex
        user = User(auth_subject=marker, kyc_status="verified", kyc_tier="test", payday=25)
        session.add(user)
        session.flush()
        account = CollectionAccount(
            user_id=user.id, provider="test", provider_account_id=marker, account_number=marker,
            account_name="Sandbox", bank_name="Sandbox",
        )
        wallet = Wallet(user_id=user.id, name="Savings")
        beneficiary = Beneficiary(
            user_id=user.id, name="Sandbox Beneficiary", bank_code="999", account_number="0000000002",
        )
        session.add_all([account, wallet, beneficiary])
        session.flush()
        user_id, wallet_id, beneficiary_id = user.id, wallet.id, beneficiary.id
    return db, FinanceService(
        db, {"test": 100_000_000}, transfer_fee_kobo=4_000, preview_secret="fixture-only-preview-key-material"
    ), (
        user_id, marker, wallet_id, beneficiary_id
    )


def credit(finance, marker, amount, received_at=PAID_AT, reference=None, fee=0):
    return finance.record_pay_in(
        provider="test", provider_account_id=marker,
        provider_reference=reference or uuid4().hex, amount_kobo=amount, currency="NGN",
        received_at=received_at, fee_kobo=fee,
    )


def refund(finance, pay_in, amount, reference=None, currency="NGN"):
    return finance.record_pay_in_refund(
        provider=pay_in.provider, provider_reference=pay_in.provider_reference,
        provider_refund_reference=reference or uuid4().hex, amount_kobo=amount,
        currency=currency, refunded_at=PAID_AT + timedelta(days=2),
    )


def add_rule(
    db, user_id, *, amount=None, bps=None, wallet_id=None, beneficiary_id=None,
    priority=10, status="active", created_at=None,
):
    with db.session.begin() as session:
        rule = SplitRule(
            user_id=user_id, name="Split rule", kind="fixed" if amount else "percentage",
            amount_kobo=amount, percentage_bps=bps, wallet_id=wallet_id, beneficiary_id=beneficiary_id,
            priority=priority, status=status,
        )
        if created_at is not None:
            rule.created_at = created_at
        session.add(rule)
        return rule


def test_allocate_integer_remainders():
    rule = SplitRule(kind="percentage", percentage_bps=3333)
    assert allocate(100, [rule, rule, rule]) == [33, 33, 33]
    with pytest.raises(FinanceError, match="invalid_rule_total"):
        allocate(100, [rule] * 4)
    with pytest.raises(FinanceError, match="insufficient_funds"):
        allocate(100, [rule, SplitRule(kind="fixed", amount_kobo=70)])


@pytest.mark.parametrize(("paid_at", "period"), [
    (datetime(2026, 2, 27, 22, 59, tzinfo=UTC), date(2026, 1, 1)),
    (datetime(2026, 2, 27, 23, 0, tzinfo=UTC), date(2026, 2, 1)),
    (datetime(2028, 2, 28, 23, 0, tzinfo=UTC), date(2028, 2, 1)),
    (datetime(2026, 4, 29, 23, 0, tzinfo=UTC), date(2026, 4, 1)),
    (datetime(2027, 1, 5, 9, 0, tzinfo=UTC), date(2026, 12, 1)),
])
def test_lagos_monthly_cycle_clamps_31st(paid_at, period):
    assert _month_for(31, paid_at) == period


def test_zero_rounded_rule_does_not_make_otherwise_successful_execution_partial(system):
    db, finance, (user, marker, wallet, beneficiary) = system
    add_rule(db, user, amount=1, wallet_id=wallet)
    add_rule(db, user, bps=1, beneficiary_id=beneficiary)
    deposit = credit(finance, marker, 100)
    execution = finance.execute(user, cycle_id=deposit.cycle_id)
    assert execution.status == "completed"
    assert {row["skip_reason"] for row in execution.rule_snapshot} == {None, "rounded_to_zero"}


def test_prd_priority_ties_skips_and_original_percentage_base(system):
    db, finance, (user, marker, wallet, _) = system
    with db.session.begin() as session:
        skipped_wallet = Wallet(user_id=user, name="Skipped")
        percent_wallet = Wallet(user_id=user, name="Percentage")
        paused_wallet = Wallet(user_id=user, name="Paused")
        session.add_all([skipped_wallet, percent_wallet, paused_wallet])
    later = add_rule(
        db, user, amount=5_000, wallet_id=skipped_wallet.id, priority=1,
        created_at=PAID_AT + timedelta(seconds=1),
    )
    earlier = add_rule(db, user, amount=6_000, wallet_id=wallet, priority=1, created_at=PAID_AT)
    percent = add_rule(db, user, bps=2500, wallet_id=percent_wallet.id, priority=10)
    add_rule(db, user, amount=10_000, wallet_id=paused_wallet.id, priority=1, status="paused")
    pay_in = credit(finance, marker, 10_000)
    execution = finance.execute(user, cycle_id=pay_in.cycle_id, automatic=True)
    assert execution.status == "partial_failure"
    assert execution.trigger == "automatic"
    assert execution.allocated_kobo == 8_500 and execution.residual_kobo == 1_500
    assert [row["rule_id"] for row in execution.rule_snapshot] == [str(earlier.id), str(later.id), str(percent.id)]
    skipped = execution.rule_snapshot[1]
    assert skipped["priority"] == 1 and skipped["requested_kobo"] == 5_000
    assert skipped["available_kobo"] == 4_000 and skipped["allocation_kobo"] == 0
    assert skipped["status"] == "skipped" and skipped["skip_reason"] == "insufficient_funds"
    assert skipped["transfer_intent_id"] is None
    with db.session() as session:
        assert session.scalar(select(Job).where(Job.reference == f"payin:{pay_in.id}")) is not None
        assert wallet_balance_kobo(session, user, wallet) == 6_000
        assert wallet_balance_kobo(session, user, percent_wallet.id) == 2_500
        assert wallet_balance_kobo(session, user, skipped_wallet.id) == 0
        assert session.get(TransferIntent, UUID(execution.rule_snapshot[2]["transfer_intent_id"])).status == "settled"


def test_all_skipped_records_failed_once_and_preserves_available_funds(system):
    db, finance, (user, marker, _, beneficiary) = system
    add_rule(db, user, amount=9_000, beneficiary_id=beneficiary)
    pay_in = credit(finance, marker, 12_999)
    execution = finance.execute(user, cycle_id=pay_in.cycle_id, idempotency_key="all-skipped")
    assert execution.status == "failed" and execution.trigger == "manual"
    assert execution.allocated_kobo == 0 and execution.residual_kobo == 12_999
    assert execution.rule_snapshot[0]["skip_reason"] == "insufficient_funds"
    assert finance.execute(user, cycle_id=pay_in.cycle_id, automatic=True).id == execution.id
    assert finance.balance(user)["reserved_kobo"] == 0
    assert finance.balance(user)["available_kobo"] == 12_999


def test_internal_hepaid_goal_returns_only_settled_owned_funds(system):
    db, finance, (user, marker, wallet, _) = system
    with db.session.begin() as session:
        session.scalar(select(CollectionAccount).where(CollectionAccount.user_id == user)).provider = "hepaid"
    pay_in = finance.record_pay_in(
        provider="hepaid", provider_account_id=marker, provider_reference=uuid4().hex,
        amount_kobo=1_000, currency="NGN", received_at=PAID_AT,
    )
    add_rule(db, user, amount=600, wallet_id=wallet)
    execution = finance.execute(user, cycle_id=pay_in.cycle_id)
    assert execution.status == "completed"
    assert finance.balance(user)["savings_kobo"] == 600
    journal = finance.return_wallet_funds(user, wallet, 300, idempotency_key="goal-return")
    assert finance.return_wallet_funds(user, wallet, 300, idempotency_key="goal-return").id == journal.id
    assert journal.kind == "wallet_return" and journal.debit_account == f"wallet:{wallet}"
    assert journal.credit_account == "available"
    with pytest.raises(FinanceError, match="idempotency_conflict"):
        finance.return_wallet_funds(user, wallet, 301, idempotency_key="goal-return")
    with pytest.raises(FinanceError, match="insufficient_wallet_funds"):
        finance.return_wallet_funds(user, wallet, 301, idempotency_key="another")
    assert finance.balance(user)["savings_kobo"] == 300
    assert finance.balance(user)["available_kobo"] == 700
    with db.session() as session:
        assert wallet_balance_kobo(session, user, wallet) == 300
        assert session.get(PayCycle, pay_in.cycle_id).income_kobo == 1_000


def test_salary_fee_reservation_settlement_and_reversal(system):
    db, finance, (user, marker, wallet, beneficiary) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=60_000_000)
    add_rule(db, user, bps=1000, wallet_id=wallet)
    add_rule(db, user, amount=10_000_000, wallet_id=wallet)
    add_rule(db, user, amount=5_000_000, wallet_id=wallet)
    add_rule(db, user, amount=20_000_000, beneficiary_id=beneficiary)

    first = credit(finance, marker, 40_000_000)
    with pytest.raises(FinanceError, match="salary_threshold_pending"):
        finance.execute(user, cycle_id=first.cycle_id, automatic=True)
    second = credit(finance, marker, 20_000_000, PAID_AT + timedelta(days=31))
    assert second.cycle_id == first.cycle_id
    execution = finance.execute(user, cycle_id=first.cycle_id, idempotency_key="user-command")
    assert execution.allocated_kobo == 41_000_000 and execution.residual_kobo == 18_996_000
    assert finance.execute(user, cycle_id=first.cycle_id, idempotency_key="user-command").id == execution.id
    assert finance.execute(user, cycle_id=first.cycle_id, automatic=True).id == execution.id
    with pytest.raises(FinanceError, match="idempotency_conflict"):
        finance.execute(user, cycle_id=uuid4(), idempotency_key="user-command")
    with db.session() as session:
        intent = session.scalar(select(TransferIntent).where(
            TransferIntent.execution_id == execution.id, TransferIntent.destination_kind == "beneficiary"
        ))
    assert finance.balance(user) == {
        "available_kobo": 18_996_000, "reserved_kobo": 20_004_000,
        "savings_kobo": 21_000_000, "currency": "NGN", "status": "active",
        "refund_unreconciled_kobo": 0,
    }
    assert finance.transfer_for_dispatch(intent.provider_reference)[1] is True
    assert finance.transfer_for_dispatch(intent.provider_reference)[1] is False
    for provider_status, expected in [("unknown", "unknown"), ("success", "settled"), ("pending", "settled")]:
        assert finance.apply_transfer_status(
            intent.provider_reference, status=provider_status, amount_kobo=20_000_000,
            currency="NGN", fee_kobo=3_000,
        ).status == expected
    assert finance.balance(user)["available_kobo"] == 18_997_000
    assert finance.balance(user)["reserved_kobo"] == 0
    for _ in range(2):
        assert finance.apply_transfer_status(
            intent.provider_reference, status="reversed", amount_kobo=20_000_000, currency="NGN",
        ).status == "reversed"
    assert finance.balance(user)["available_kobo"] == 38_997_000
    with db.session() as session:
        journals = list(session.scalars(select(Journal).where(Journal.user_id == user)))
        posting = next(row for row in journals if row.kind == "reversal")
        assert session.get(Journal, posting.reverses_id).kind == "settlement"
        assert sum(row.amount_kobo for row in journals if row.kind == "provider_fee") == 3_000


def test_duplicate_deposit_extra_income_and_tier_rollback(system):
    db, finance, (user, marker, wallet, _) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=10_000)
    pay_in = credit(finance, marker, 10_000)
    assert credit(finance, marker, 10_000, reference=pay_in.provider_reference).id == pay_in.id
    with db.session() as session:
        notify = session.scalars(select(Job).where(
            Job.kind == "notify", Job.reference == f"payin:{pay_in.id}:salary_received",
        )).one()
        assert notify.payload == {
            "user_id": str(user), "event": "salary_received", "pay_in_id": str(pay_in.id),
        }
    with pytest.raises(FinanceError, match="pay_in_reference_conflict"):
        credit(finance, marker, 10_001, reference=pay_in.provider_reference)
    add_rule(db, user, amount=9_000, wallet_id=wallet)
    with pytest.raises(FinanceError, match="kyc_tier_limit_exceeded"):
        FinanceService(db, {"test": 8_000}).execute(user, cycle_id=pay_in.cycle_id)
    with db.session() as session:
        assert session.get(PayCycle, pay_in.cycle_id).executed_at is None
        assert session.scalar(select(func.count()).select_from(Execution).where(Execution.user_id == user)) == 0
    assert finance.balance(user)["available_kobo"] == 10_000
    finance.execute(user, cycle_id=pay_in.cycle_id)
    assert credit(finance, marker, 5_000).cycle_id is None
    assert finance.balance(user)["available_kobo"] == 6_000


def test_fee_discrepancy_and_authoritative_failure(system):
    db, finance, (user, marker, _, beneficiary) = system
    add_rule(db, user, amount=9_000, beneficiary_id=beneficiary)
    pay_in = credit(finance, marker, 13_000)
    execution = finance.execute(user, cycle_id=pay_in.cycle_id)
    with db.session() as session:
        intent = session.scalar(select(TransferIntent).where(TransferIntent.execution_id == execution.id))
    reference = intent.provider_reference
    finance.transfer_for_dispatch(reference)
    for fee in (None, 4_001):
        assert finance.apply_transfer_status(
            reference, status="failed", amount_kobo=9_000, currency="NGN", fee_kobo=fee,
        ).status == "reconciliation"
        assert finance.balance(user)["reserved_kobo"] == 13_000
    for _ in range(2):
        assert finance.apply_transfer_status(
            reference, status="failed", amount_kobo=9_000, currency="NGN", fee_kobo=0,
        ).status == "failed"
    assert finance.balance(user)["available_kobo"] == 13_000
    assert finance.balance(user)["reserved_kobo"] == 0


def test_inbound_fee_is_separate_from_gross_eligibility(system):
    db, finance, (user, marker, wallet, _) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=10_000)
    add_rule(db, user, bps=5000, wallet_id=wallet)
    pay_in = credit(finance, marker, 10_000, fee=1_000)
    execution = finance.execute(user, cycle_id=pay_in.cycle_id, automatic=True)
    assert execution.allocated_kobo == 5_000
    assert execution.residual_kobo == 4_000
    assert finance.balance(user)["available_kobo"] == 4_000
    with db.session() as session:
        assert session.scalar(select(Journal.amount_kobo).where(
            Journal.user_id == user, Journal.kind == "pay_in_fee",
        )) == 1_000


def test_partial_pay_in_refund_updates_cycle_and_is_idempotent(system):
    db, finance, (user, marker, wallet, _) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=10_000)
    add_rule(db, user, bps=5000, wallet_id=wallet)
    pay_in = credit(finance, marker, 10_000)
    reversal = refund(finance, pay_in, 1_500)
    assert refund(finance, pay_in, 1_500, reference=reversal.provider_refund_reference).id == reversal.id
    with pytest.raises(FinanceError, match="pay_in_refund_reference_conflict"):
        refund(finance, pay_in, 1_501, reference=reversal.provider_refund_reference)
    with pytest.raises(FinanceError, match="pay_in_refund_exceeds_original"):
        refund(finance, pay_in, 8_501)
    assert finance.balance(user)["available_kobo"] == 8_500
    with pytest.raises(FinanceError, match="salary_threshold_pending"):
        finance.execute(user, cycle_id=pay_in.cycle_id, automatic=True)
    execution = finance.execute(user, cycle_id=pay_in.cycle_id)
    assert execution.allocated_kobo == execution.residual_kobo == 4_250
    with db.session() as session:
        assert session.get(PayIn, pay_in.id).amount_kobo == 10_000
        assert session.get(PayCycle, pay_in.cycle_id).income_kobo == 8_500
        [journal] = session.scalars(select(Journal).where(
            Journal.user_id == user, Journal.kind == "pay_in_refund",
        )).all()
        assert (journal.debit_account, journal.credit_account, journal.amount_kobo) == (
            "available", "provider_cash", 1_500,
        )


@pytest.mark.parametrize("fee", [0, 100])
def test_full_refund_to_uncommitted_cycle_uses_only_its_own_net_credit(system, fee):
    db, finance, (user, marker, _, _) = system
    pay_in = credit(finance, marker, 1_000, fee=fee)
    # A distinct, uncommitted receipt cannot be used to cover this pay-in's collected fee.
    credit(finance, marker, 400)
    reversal = refund(finance, pay_in, 1_000)
    assert reversal.available_debit_kobo == 1_000 - fee
    assert reversal.unreconciled_kobo == fee
    balance = finance.balance(user)
    assert balance["available_kobo"] == 400
    assert balance["refund_unreconciled_kobo"] == fee
    assert balance["status"] == ("frozen" if fee else "active")
    with db.session() as session:
        assert session.get(PayCycle, pay_in.cycle_id).income_kobo == 400
        assert session.scalar(select(func.sum(Journal.amount_kobo)).where(
            Journal.user_id == user, Journal.event_key.startswith(f"refund:{reversal.id}:"),
        )) == 1_000


@pytest.mark.parametrize("first_dispatched", [False, True])
def test_refund_of_reserved_funds_freezes_but_allows_verified_settlement(system, first_dispatched):
    db, finance, (user, marker, _, beneficiary) = system
    add_rule(db, user, amount=9_000, beneficiary_id=beneficiary)
    pay_in = credit(finance, marker, 13_000)
    execution = finance.execute(user, cycle_id=pay_in.cycle_id)
    with db.session() as session:
        transfer = session.scalar(select(TransferIntent).where(TransferIntent.execution_id == execution.id))
    reference = transfer.provider_reference
    if first_dispatched:
        assert finance.transfer_for_dispatch(reference)[1] is True
    reversal = refund(finance, pay_in, 5_000)
    assert reversal.available_debit_kobo == 0 and reversal.unreconciled_kobo == 5_000
    assert finance.balance(user)["reserved_kobo"] == 13_000
    assert finance.balance(user)["status"] == "frozen"
    subsequent = credit(finance, marker, 15_000, PAID_AT + timedelta(days=31))
    with pytest.raises(FinanceError, match="collection_account_frozen|execution_in_progress"):
        finance.execute(user, cycle_id=subsequent.cycle_id)
    if first_dispatched:
        finance.apply_transfer_status(
            reference, status="success", amount_kobo=9_000, currency="NGN", fee_kobo=4_000,
        )
        assert finance.balance(user)["reserved_kobo"] == 0
        assert finance.balance(user)["status"] == "frozen"
        assert finance.balance(user)["refund_unreconciled_kobo"] == 5_000
        with pytest.raises(FinanceError, match="collection_account_frozen"):
            finance.execute(user, cycle_id=subsequent.cycle_id)
    else:
        with pytest.raises(FinanceError, match="collection_account_frozen"):
            finance.transfer_for_dispatch(reference)
        assert finance.balance(user)["reserved_kobo"] == 13_000


def test_refund_of_settled_savings_preserves_existing_allocation(system):
    db, finance, (user, marker, wallet, _) = system
    add_rule(db, user, amount=8_000, wallet_id=wallet)
    pay_in = credit(finance, marker, 10_000)
    finance.execute(user, cycle_id=pay_in.cycle_id)
    reversal = refund(finance, pay_in, 8_000)
    assert reversal.unreconciled_kobo == 8_000
    assert finance.balance(user) == {
        "available_kobo": 2_000, "reserved_kobo": 0, "savings_kobo": 8_000,
        "currency": "NGN", "status": "frozen", "refund_unreconciled_kobo": 8_000,
    }


def test_implicit_execution_skips_fully_refunded_cycle(system):
    db, finance, (user, marker, wallet, _) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=10_000)
    add_rule(db, user, amount=8_000, wallet_id=wallet)
    earlier = credit(finance, marker, 10_000)
    refund(finance, earlier, 10_000)
    later = credit(finance, marker, 10_000, PAID_AT + timedelta(days=31))
    assert finance.execute(user).cycle_id == later.cycle_id


@pytest.mark.parametrize("amount,currency", [(0, "NGN"), (True, "NGN"), (2**63, "NGN"), (1, "USD")])
def test_refund_rejects_unsupported_amounts_and_currency(system, amount, currency):
    _, finance, (user, marker, _, _) = system
    pay_in = credit(finance, marker, 1_000)
    with pytest.raises(FinanceError, match="invalid_pay_in_refund"):
        refund(finance, pay_in, amount, currency=currency)
    assert finance.balance(user)["available_kobo"] == 1_000


def test_recipient_binding_and_kyc_rechecked_at_dispatch(system):
    db, finance, (user, marker, _, beneficiary) = system
    add_rule(db, user, amount=9_000, beneficiary_id=beneficiary)
    pay_in = credit(finance, marker, 13_000)
    execution = finance.execute(user, cycle_id=pay_in.cycle_id)
    with db.session.begin() as session:
        intent = session.scalar(select(TransferIntent).where(TransferIntent.execution_id == execution.id))
        session.get(User, user).kyc_status = "pending"
    with pytest.raises(FinanceError, match="kyc_required"):
        finance.transfer_for_dispatch(intent.provider_reference, provider_recipient_code="RCP_original")
    assert finance.get_transfer(intent.provider_reference).status == "queued"
    with db.session.begin() as session:
        session.get(User, user).kyc_status = "verified"
    assert finance.transfer_for_dispatch(
        intent.provider_reference, provider_recipient_code="RCP_original",
    )[1] is True
    with pytest.raises(FinanceError, match="transfer_details_mismatch"):
        finance.apply_transfer_status(
            intent.provider_reference, status="success", amount_kobo=9_000, currency="NGN",
            fee_kobo=0, provider_recipient_code="RCP_different",
        )
    assert finance.balance(user)["reserved_kobo"] == 13_000


def test_event_deduplication_and_expired_job_lease(system):
    db, _, (_, marker, _, _) = system
    arguments = dict(provider="test", event_key=marker, event_type="deposit", provider_reference=marker, payload={})
    assert record_provider_event(db, **arguments).id == record_provider_event(db, **arguments).id
    custom_kind = marker
    with db.session.begin() as session:
        enqueue_job(session, custom_kind, marker)
        enqueue_job(session, custom_kind, marker)
    [first] = claim_jobs(db, kinds=[custom_kind])
    with db.session.begin() as session:
        session.get(Job, first.id).lease_until = datetime.now(UTC) - timedelta(seconds=1)
    [replacement] = claim_jobs(db, kinds=[custom_kind])
    assert first.id == replacement.id and replacement.attempts == 2
    assert not finish_job(db, first.id, first.lease_token)
    assert finish_job(db, replacement.id, replacement.lease_token)


@pytest.mark.parametrize("old_job_status", ["failed", "leased"])
def test_eligibility_change_rearms_cycle_without_reusing_old_job(system, old_job_status):
    db, finance, (user, marker, wallet, _) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=10_000)
    add_rule(db, user, amount=9_000, wallet_id=wallet)
    deposit = credit(finance, marker, 10_000)
    with db.session.begin() as session:
        session.get(User, user).kyc_status = "pending"
        prior_job = session.scalar(select(Job).where(
            Job.kind == "auto_execute", Job.reference == f"payin:{deposit.id}",
        ))
        prior_job.status = old_job_status
        rearm_auto_cycles(session, user, trigger_reference="kyc:not_verified")
    with pytest.raises(FinanceError, match="kyc_required"):
        finance.execute(user, cycle_id=deposit.cycle_id, automatic=True)
    with db.session.begin() as session:
        session.get(User, user).kyc_status = "verified"
        for _ in range(2):
            rearm_auto_cycles(session, user, trigger_reference="kyc:verified")
    with db.session() as session:
        assert session.scalar(select(Job).where(
            Job.reference == f"rearm:kyc:not_verified:{deposit.cycle_id}",
        )) is None
        replacement = session.scalar(select(Job).where(
            Job.reference == f"rearm:kyc:verified:{deposit.cycle_id}",
        ))
        assert replacement.status == "queued"
        assert replacement.attempts == 0
        assert session.get(Job, prior_job.id).status == old_job_status
    execution = finance.execute(
        user, cycle_id=UUID(replacement.payload["cycle_id"]), automatic=True,
    )
    assert finance.execute(user, cycle_id=deposit.cycle_id, automatic=True).id == execution.id


def test_terminal_execution_rearms_funded_cycle_waiting_for_reservations(system):
    db, finance, (user, marker, _, beneficiary) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=13_000)
    add_rule(db, user, amount=9_000, beneficiary_id=beneficiary)
    previous = credit(finance, marker, 13_000)
    latest = credit(finance, marker, 13_000, PAID_AT + timedelta(days=31))
    execution = finance.execute(user, cycle_id=previous.cycle_id)
    with pytest.raises(FinanceError, match="execution_in_progress"):
        finance.execute(user, cycle_id=latest.cycle_id, automatic=True)
    with db.session() as session:
        transfer = session.scalar(select(TransferIntent).where(TransferIntent.execution_id == execution.id))
    finance.transfer_for_dispatch(transfer.provider_reference)
    finance.apply_transfer_status(
        transfer.provider_reference, status="success", amount_kobo=9_000, currency="NGN", fee_kobo=4_000,
    )
    with db.session() as session:
        replacement = session.scalar(select(Job).where(
            Job.reference == f"rearm:execution:{execution.id}:completed:{latest.cycle_id}",
        ))
        assert replacement.status == "queued"
    latest_execution = finance.execute(user, cycle_id=latest.cycle_id, automatic=True)
    assert latest_execution.id != execution.id
    assert finance.balance(user)["reserved_kobo"] == 13_000


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL", "").startswith("postgres"), reason="requires PostgreSQL")
def test_postgres_manual_and_automatic_race(system):
    db, finance, (user, marker, wallet, _) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=10_000)
    pay_in = credit(finance, marker, 10_000)
    add_rule(db, user, amount=9_000, wallet_id=wallet)
    confirmation = finance.preview_execution(user, pay_in.cycle_id)["preview_confirmation"]
    barrier = Barrier(2)

    def request(automatic):
        barrier.wait(timeout=5)
        try:
            return finance.execute(
                user, cycle_id=pay_in.cycle_id, automatic=automatic,
                preview_confirmation=None if automatic else confirmation,
            ).id
        except FinanceError as exc:
            assert exc.code == "cycle_already_executed"
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = set(pool.map(request, [True, False]))
    with db.session() as session:
        [execution] = session.scalars(select(Execution).where(Execution.user_id == user)).all()
        assert responses - {None} == {execution.id}
        assert session.scalar(select(func.count()).select_from(PayIn).where(PayIn.user_id == user)) == 1
    assert finance.balance(user)["available_kobo"] == 1_000


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL", "").startswith("postgres"), reason="requires PostgreSQL")
def test_postgres_rule_creation_serializes_duplicate_destination(system):
    from fastapi import HTTPException

    from app.api import SplitRuleInput, create_split_rule

    db, _, (user_id, _, wallet, _) = system
    barrier = Barrier(2)
    body = SplitRuleInput(
        name="Goal", kind="fixed", amount_kobo=900, wallet_id=wallet, priority=1, status="draft",
    )

    def create(_):
        with db.session() as session:
            user = session.get(User, user_id)
            barrier.wait(timeout=5)
            try:
                create_split_rule(body, user, session)
            except HTTPException as exc:
                return exc.status_code
            return 201

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, range(2))) == [201, 409]
    with db.session() as session:
        assert session.scalar(select(func.count()).select_from(SplitRule).where(
            SplitRule.user_id == user_id, SplitRule.wallet_id == wallet,
        )) == 1


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL", "").startswith("postgres"), reason="requires PostgreSQL")
def test_postgres_competing_reservations_for_user(system):
    db, finance, (user, marker, _, beneficiary) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=13_000)
    cycles = [
        credit(finance, marker, 13_000).cycle_id,
        credit(finance, marker, 13_000, PAID_AT + timedelta(days=31)).cycle_id,
    ]
    assert len(set(cycles)) == 2
    add_rule(db, user, amount=9_000, beneficiary_id=beneficiary)
    barrier = Barrier(2)

    def execute(cycle):
        barrier.wait(timeout=5)
        try:
            return finance.execute(user, cycle_id=cycle).status
        except FinanceError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(execute, cycles)) == ["execution_in_progress", "pending"]
    assert finance.balance(user)["reserved_kobo"] == 13_000
    assert finance.balance(user)["available_kobo"] == 13_000


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL", "").startswith("postgres"), reason="requires PostgreSQL")
def test_postgres_concurrent_provider_calls_and_immutable_journal(system):
    db, finance, (user, marker, _, beneficiary) = system
    add_rule(db, user, amount=9_000, beneficiary_id=beneficiary)
    pay_in = credit(finance, marker, 13_000)
    execution = finance.execute(user, cycle_id=pay_in.cycle_id)
    with db.session() as session:
        intent = session.scalar(select(TransferIntent).where(TransferIntent.execution_id == execution.id))
    barrier = Barrier(2)

    def claim(_):
        barrier.wait(timeout=5)
        return finance.transfer_for_dispatch(intent.provider_reference)[1]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(claim, range(2))) == [False, True]
    with pytest.raises(DBAPIError, match="append-only"):
        with db.session.begin() as session:
            session.execute(update(Journal).where(Journal.user_id == user).values(amount_kobo=1))


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL", "").startswith("postgres"), reason="requires PostgreSQL")
def test_postgres_refund_races_execution_and_remains_immutable(system):
    db, finance, (user, marker, _, beneficiary) = system
    add_rule(db, user, amount=9_000, beneficiary_id=beneficiary)
    pay_in = credit(finance, marker, 13_000)
    barrier = Barrier(2)

    def execute():
        barrier.wait(timeout=5)
        return finance.execute(user, cycle_id=pay_in.cycle_id).status

    def reverse():
        barrier.wait(timeout=5)
        return refund(finance, pay_in, 5_000)

    with ThreadPoolExecutor(max_workers=2) as pool:
        execution_future = pool.submit(execute)
        refund_future = pool.submit(reverse)
        result = execution_future.result()
        reversal = refund_future.result()
    balance = finance.balance(user)
    if result == "pending":
        assert (balance["available_kobo"], balance["reserved_kobo"], balance["status"]) == (0, 13_000, "frozen")
        assert reversal.unreconciled_kobo == 5_000
    else:
        assert result == "failed"
        assert (balance["available_kobo"], balance["reserved_kobo"], balance["status"]) == (8_000, 0, "active")
        assert reversal.unreconciled_kobo == 0
    with pytest.raises(DBAPIError, match="append-only"):
        with db.session.begin() as session:
            session.execute(update(PayInRefund).where(PayInRefund.id == reversal.id).values(amount_kobo=1))


def test_operator_redrive_of_ambiguous_transfer_never_submits_again(system, monkeypatch):
    from app import runtime
    from app.providers import Transfer

    db, finance, (user, marker, _, beneficiary) = system
    finance.configure_cycle(user, payday=25, expected_salary_kobo=100_000)
    add_rule(db, user, amount=20_000, beneficiary_id=beneficiary)
    incoming = credit(finance, marker, 100_000)
    execution = finance.execute(user, cycle_id=incoming.cycle_id, automatic=True)
    with db.session() as session:
        transfer = session.scalars(select(TransferIntent).where(
            TransferIntent.execution_id == execution.id,
        )).one()
        reference = transfer.provider_reference

    with pytest.raises(FinanceError, match="transfer_not_eligible_for_reconciliation"):
        runtime.request_transfer_reconciliation(db, reference)
    finance.transfer_for_dispatch(reference, provider_recipient_code="RCP_fixture")
    runtime.request_transfer_reconciliation(db, reference)
    runtime.request_transfer_reconciliation(db, reference)

    verified = []

    class Provider:
        def verify_transfer(self, ref):
            verified.append(ref)
            return Transfer(ref, 20_000, "RCP_fixture", "success", 1_000)

    monkeypatch.setattr(runtime, "paystack", Provider)
    with db.session.begin() as session:
        session.scalar(select(CollectionAccount).where(CollectionAccount.user_id == user)).provider = "paystack"
    monkeypatch.setattr(runtime, "finance", lambda database: finance)
    with db.session() as session:
        job = session.scalars(select(Job).where(
            Job.kind == "transfer_verify", Job.reference.startswith(f"{reference}:"),
        )).one()
    runtime._transfer(db, job.payload["transfer_reference"], dispatch=False)
    assert verified == [reference]
    assert finance.get_transfer(reference).status == "settled"
    assert finance.balance(user)["reserved_kobo"] == 0


def test_refund_batch_rolls_back_if_total_exceeds_verified_original(system):
    db, finance, (user, marker, _, _) = system
    deposited = credit(finance, marker, 100_000)
    timestamp = PAID_AT + timedelta(hours=1)
    first, second = uuid4().hex, uuid4().hex
    with pytest.raises(FinanceError, match="pay_in_refund_exceeds_original"):
        finance.record_pay_in_refunds(
            provider="test", provider_reference=deposited.provider_reference, currency="NGN",
            refunds=[(first, 60_000, timestamp), (second, 50_000, timestamp)],
        )
    assert finance.balance(user)["available_kobo"] == 100_000
    with db.session() as session:
        assert session.scalar(select(PayInRefund).where(PayInRefund.pay_in_id == deposited.id)) is None
    posted = finance.record_pay_in_refunds(
        provider="test", provider_reference=deposited.provider_reference, currency="NGN",
        refunds=[(first, 60_000, timestamp), (second, 30_000, timestamp)],
    )
    assert sum(refund.available_debit_kobo for refund in posted) == 90_000
    assert finance.balance(user)["available_kobo"] == 10_000


def test_execution_preview_uses_priority_without_reserving(system):
    db, finance, (user, marker, wallet, beneficiary) = system
    deposit = credit(finance, marker, 100_000)
    add_rule(db, user, amount=150_000, wallet_id=wallet)
    add_rule(db, user, amount=10_000, beneficiary_id=beneficiary)
    with db.session.begin() as session:
        row = session.scalar(select(SplitRule).where(SplitRule.wallet_id == wallet))
        row.priority = 1
    preview = finance.preview_execution(user, deposit.cycle_id)
    assert [row["status"] for row in preview["rules"]] == ["skipped", "selected"]
    assert all(row["transfer_intent_id"] is None for row in preview["rules"])
    assert finance.balance(user)["reserved_kobo"] == 0
    assert preview["rules"][1]["fee_reserve_kobo"] == 4_000
    assert preview["rules"][1]["destination"]["account_last_four"] == "0002"
    execution = finance.execute(user, cycle_id=deposit.cycle_id, preview_confirmation=preview["preview_confirmation"])
    assert execution.allocated_kobo == preview["allocation_kobo"]


@pytest.mark.parametrize("change", ["rule", "balance", "destination", "fee"])
def test_confirmed_preview_rejects_material_change_without_financial_writes(system, change):
    db, finance, (user, marker, _, beneficiary) = system
    deposit = credit(finance, marker, 100_000)
    add_rule(db, user, amount=30_000, beneficiary_id=beneficiary)
    confirmation = finance.preview_execution(user, deposit.cycle_id)["preview_confirmation"]
    if change == "balance":
        credit(finance, marker, 10_000, PAID_AT + timedelta(days=31))
    elif change == "fee":
        finance.transfer_fee_kobo += 100
    else:
        with db.session.begin() as session:
            if change == "rule":
                rule = session.scalar(select(SplitRule).where(SplitRule.beneficiary_id == beneficiary))
                rule.amount_kobo += 100
            else:
                session.get(Beneficiary, beneficiary).account_name = "Changed beneficiary fixture"
    before = finance.balance(user)
    with pytest.raises(FinanceError, match="split_preview_stale"):
        finance.execute(user, cycle_id=deposit.cycle_id, idempotency_key="stale-preview",
                        preview_confirmation=confirmation)
    assert finance.balance(user) == before
    with db.session() as session:
        assert session.scalar(select(Execution).where(Execution.user_id == user)) is None
        assert session.scalar(select(TransferIntent).where(TransferIntent.user_id == user)) is None


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL", "").startswith("postgres"), reason="requires PostgreSQL")
def test_concurrent_confirmations_replay_one_idempotent_execution(system, monkeypatch):
    db, finance, (user, marker, wallet, _) = system
    deposit = credit(finance, marker, 100_000)
    add_rule(db, user, amount=30_000, wallet_id=wallet)
    confirmation = finance.preview_execution(user, deposit.cycle_id)["preview_confirmation"]
    barrier = Barrier(2)

    def request():
        barrier.wait(timeout=5)
        return finance.execute(user, cycle_id=deposit.cycle_id, preview_confirmation=confirmation,
                               idempotency_key="same-confirmed-request").id

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(request), pool.submit(request)
        assert first.result() == second.result()
    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(minutes=11)

    monkeypatch.setattr("app.finance.datetime", Later)
    replay = finance.execute(user, cycle_id=deposit.cycle_id, preview_confirmation=confirmation,
                             idempotency_key="same-confirmed-request", require_preview=True)
    assert replay.id == first.result()
    with pytest.raises(FinanceError, match="idempotency_conflict"):
        finance.execute(user, cycle_id=deposit.cycle_id, preview_confirmation="different-confirmation",
                        idempotency_key="same-confirmed-request")
    with db.session() as session:
        assert len(session.scalars(select(Execution).where(Execution.user_id == user)).all()) == 1


def test_legacy_idempotency_replay_does_not_require_new_preview(system):
    _, finance, (user, marker, wallet, _) = system
    deposit = credit(finance, marker, 10_000)
    add_rule(finance.db, user, amount=3_000, wallet_id=wallet)
    first = finance.execute(user, cycle_id=deposit.cycle_id, idempotency_key="legacy-fixture")
    replay = finance.execute(user, cycle_id=deposit.cycle_id, idempotency_key="legacy-fixture", require_preview=True)
    assert replay.id == first.id


def test_unused_preview_expires_before_any_reservation(system, monkeypatch):
    db, finance, (user, marker, wallet, _) = system
    deposit = credit(finance, marker, 10_000)
    add_rule(db, user, amount=3_000, wallet_id=wallet)
    confirmation = finance.preview_execution(user, deposit.cycle_id)["preview_confirmation"]

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(minutes=11)

    monkeypatch.setattr("app.finance.datetime", Later)
    with pytest.raises(FinanceError, match="split_preview_stale"):
        finance.execute(user, cycle_id=deposit.cycle_id, preview_confirmation=confirmation, require_preview=True)
    assert finance.balance(user)["available_kobo"] == 10_000
    with db.session() as session:
        assert session.scalar(select(Execution).where(Execution.user_id == user)) is None


@pytest.mark.parametrize("provider_status", ["failed", "success"])
def test_receipt_totals_track_postings_and_later_reversal(system, provider_status):
    db, finance, (user, marker, wallet, beneficiary) = system
    add_rule(db, user, amount=10_000, wallet_id=wallet)
    add_rule(db, user, amount=50_000, beneficiary_id=beneficiary)
    deposit = credit(finance, marker, 100_000)
    execution = finance.execute(user, cycle_id=deposit.cycle_id)

    def receipt_totals():
        with db.session() as session:
            intents = list(session.scalars(select(TransferIntent).where(
                TransferIntent.execution_id == execution.id,
            )))
            return execution_receipt_totals(session, execution, intents)

    assert receipt_totals() == {
        "reserved_kobo": 54_000, "settled_wallet_kobo": 10_000, "settled_beneficiary_kobo": 0,
        "charged_fee_kobo": 0, "released_reserve_kobo": 0, "reversed_principal_kobo": 0,
        "residual_after_execution_postings_kobo": 36_000,
    }
    with db.session() as session:
        payout = session.scalar(select(TransferIntent).where(
            TransferIntent.execution_id == execution.id, TransferIntent.destination_kind == "beneficiary",
        ))
    finance.transfer_for_dispatch(payout.provider_reference)
    finance.apply_transfer_status(
        payout.provider_reference, status=provider_status, amount_kobo=50_000, currency="NGN", fee_kobo=1_000,
    )
    if provider_status == "success":
        assert receipt_totals()["settled_beneficiary_kobo"] == 50_000
        assert receipt_totals()["residual_after_execution_postings_kobo"] == 39_000
        finance.apply_transfer_status(
            payout.provider_reference, status="reversed", amount_kobo=50_000, currency="NGN", fee_kobo=1_000,
        )
    assert receipt_totals() == {
        "reserved_kobo": 0, "settled_wallet_kobo": 10_000, "settled_beneficiary_kobo": 0,
        "charged_fee_kobo": 1_000, "released_reserve_kobo": 3_000 if provider_status == "success" else 53_000,
        "reversed_principal_kobo": 50_000 if provider_status == "success" else 0,
        "residual_after_execution_postings_kobo": 89_000,
    }
    assert finance.balance(user)["available_kobo"] == 89_000
    with db.session() as session:
        notices = session.scalars(select(Job).where(
            Job.kind == "notify", Job.reference == f"transfer:{payout.id}:receipt",
        )).all()
        assert len(notices) == int(provider_status == "success")
        if notices:
            assert notices[0].payload["event"] == "transfer_receipt"
