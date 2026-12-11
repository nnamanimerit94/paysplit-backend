from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index,
    Integer, JSON, String, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Record:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Record, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("payday BETWEEN 1 AND 31", name="ck_user_payday"),
        CheckConstraint("expected_salary_kobo > 0", name="ck_user_expected_salary"),
    )

    auth_subject: Mapped[str] = mapped_column(String(255), unique=True)
    email: Mapped[str | None] = mapped_column(String(320))
    first_name: Mapped[str | None] = mapped_column(String(80))
    last_name: Mapped[str | None] = mapped_column(String(80))
    country_code: Mapped[str | None] = mapped_column(String(2))
    phone_number: Mapped[str | None] = mapped_column(String(32))
    notification_preferences: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    kyc_status: Mapped[str] = mapped_column(String(32), default="unverified")
    kyc_tier: Mapped[str | None] = mapped_column(String(32))
    payday: Mapped[int] = mapped_column(Integer, default=1)
    expected_salary_kobo: Mapped[int | None] = mapped_column(BigInteger)


class KycCheck(Record, Base):
    __tablename__ = "kyc_checks"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    reference: Mapped[str] = mapped_column(String(120), unique=True)
    status: Mapped[str] = mapped_column(String(32))
    provider: Mapped[str] = mapped_column(String(40))


class Notification(Record, Base):
    __tablename__ = "notifications"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    reference: Mapped[str] = mapped_column(String(180), unique=True)
    event: Mapped[str] = mapped_column(String(64))
    provider_delivery_id: Mapped[str | None] = mapped_column(String(120))


class Wallet(Record, Base):
    __tablename__ = "wallets"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        CheckConstraint("currency = 'NGN'", name="ck_wallet_currency"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    category: Mapped[str] = mapped_column(String(32), default="other", server_default="other")
    target_kobo: Mapped[int | None] = mapped_column(BigInteger, CheckConstraint("target_kobo > 0"))
    description: Mapped[str | None] = mapped_column(String(500))
    provider_wallet_reference: Mapped[str | None] = mapped_column(String(120), index=True, unique=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Beneficiary(Record, Base):
    __tablename__ = "beneficiaries"
    __table_args__ = (UniqueConstraint("id", "user_id"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(32), default="other", server_default="other")
    bank_name: Mapped[str | None] = mapped_column(String(120))
    account_name: Mapped[str | None] = mapped_column(String(160))
    narration: Mapped[str | None] = mapped_column(String(140))
    bank_code: Mapped[str] = mapped_column(String(32))
    account_number: Mapped[str] = mapped_column(String(10))
    provider_recipient_code: Mapped[str | None] = mapped_column(String(120))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SplitRule(Record, Base):
    __tablename__ = "split_rules"
    __table_args__ = (
        ForeignKeyConstraint(["wallet_id", "user_id"], ["wallets.id", "wallets.user_id"]),
        ForeignKeyConstraint(
            ["beneficiary_id", "user_id"], ["beneficiaries.id", "beneficiaries.user_id"]
        ),
        CheckConstraint(
            "(wallet_id IS NULL AND beneficiary_id IS NOT NULL) OR "
            "(wallet_id IS NOT NULL AND beneficiary_id IS NULL)",
            name="ck_rule_destination",
        ),
        CheckConstraint(
            "(kind = 'fixed' AND amount_kobo IS NOT NULL AND amount_kobo > 0 "
            "AND percentage_bps IS NULL) OR "
            "(kind = 'percentage' AND amount_kobo IS NULL AND percentage_bps IS NOT NULL "
            "AND percentage_bps BETWEEN 1 AND 10000)",
            name="ck_rule_amount",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))
    priority: Mapped[int] = mapped_column(
        Integer, CheckConstraint("priority BETWEEN 1 AND 10"), default=10, server_default="10",
    )
    status: Mapped[str] = mapped_column(
        String(16), CheckConstraint("status IN ('active', 'paused', 'draft')"),
        default="active", server_default="active",
    )
    amount_kobo: Mapped[int | None] = mapped_column(BigInteger)
    percentage_bps: Mapped[int | None]
    wallet_id: Mapped[UUID | None]
    beneficiary_id: Mapped[UUID | None]
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CollectionAccount(Record, Base):
    __tablename__ = "collection_accounts"
    __table_args__ = (
        UniqueConstraint("provider", "provider_account_id"),
        UniqueConstraint("provider", "account_number"),
        UniqueConstraint("id", "user_id"),
        CheckConstraint("currency = 'NGN'", name="ck_collection_currency"),
        CheckConstraint("available_kobo >= 0 AND reserved_kobo >= 0", name="ck_collection_balance"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    provider: Mapped[str] = mapped_column(String(40))
    provider_account_id: Mapped[str] = mapped_column(String(120))
    provider_customer_code: Mapped[str | None] = mapped_column(String(120))
    account_number: Mapped[str] = mapped_column(String(32))
    account_name: Mapped[str] = mapped_column(String(160))
    bank_name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    status: Mapped[str] = mapped_column(String(32), default="active")
    available_kobo: Mapped[int] = mapped_column(BigInteger, default=0)
    reserved_kobo: Mapped[int] = mapped_column(BigInteger, default=0)


class PayCycle(Record, Base):
    __tablename__ = "pay_cycles"
    __table_args__ = (
        UniqueConstraint("user_id", "period"),
        UniqueConstraint("id", "user_id"),
        CheckConstraint("income_kobo >= 0 AND expected_salary_kobo > 0", name="ck_cycle_amount"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    period: Mapped[date]
    expected_salary_kobo: Mapped[int | None] = mapped_column(BigInteger)
    income_kobo: Mapped[int] = mapped_column(BigInteger, default=0)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PayIn(Record, Base):
    __tablename__ = "pay_ins"
    __table_args__ = (
        UniqueConstraint("provider", "provider_reference"),
        UniqueConstraint("id", "user_id"),
        ForeignKeyConstraint(
            ["collection_account_id", "user_id"], ["collection_accounts.id", "collection_accounts.user_id"]
        ),
        ForeignKeyConstraint(["cycle_id", "user_id"], ["pay_cycles.id", "pay_cycles.user_id"]),
        CheckConstraint("amount_kobo > 0 AND currency = 'NGN'", name="ck_payin_amount"),
        CheckConstraint("fee_kobo >= 0 AND fee_kobo < amount_kobo", name="ck_payin_fee"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    collection_account_id: Mapped[UUID]
    cycle_id: Mapped[UUID | None]
    provider: Mapped[str] = mapped_column(String(40))
    provider_reference: Mapped[str] = mapped_column(String(120))
    amount_kobo: Mapped[int] = mapped_column(BigInteger)
    fee_kobo: Mapped[int] = mapped_column(BigInteger, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PayInRefund(Record, Base):
    __tablename__ = "pay_in_refunds"
    __table_args__ = (
        UniqueConstraint("provider", "provider_refund_reference"),
        ForeignKeyConstraint(["pay_in_id", "user_id"], ["pay_ins.id", "pay_ins.user_id"]),
        CheckConstraint(
            "amount_kobo > 0 AND available_debit_kobo BETWEEN 0 AND amount_kobo AND currency = 'NGN'",
            name="ck_payin_refund_amount",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    pay_in_id: Mapped[UUID] = mapped_column(index=True)
    provider: Mapped[str] = mapped_column(String(40))
    provider_refund_reference: Mapped[str] = mapped_column(String(120))
    amount_kobo: Mapped[int] = mapped_column(BigInteger)
    available_debit_kobo: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    refunded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    @property
    def unreconciled_kobo(self) -> int:
        return self.amount_kobo - self.available_debit_kobo


class Execution(Record, Base):
    __tablename__ = "executions"
    __table_args__ = (
        UniqueConstraint("user_id", "cycle_id"),
        UniqueConstraint("id", "user_id"),
        ForeignKeyConstraint(["cycle_id", "user_id"], ["pay_cycles.id", "pay_cycles.user_id"]),
        CheckConstraint("allocated_kobo >= 0 AND residual_kobo >= 0", name="ck_execution_amounts"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    cycle_id: Mapped[UUID]
    status: Mapped[str] = mapped_column(String(32), default="pending")
    trigger: Mapped[str] = mapped_column(
        "trigger_source", String(16), CheckConstraint("trigger_source IN ('legacy', 'manual', 'automatic')"),
        default="legacy", server_default="legacy",
    )
    allocated_kobo: Mapped[int] = mapped_column(BigInteger)
    residual_kobo: Mapped[int] = mapped_column(BigInteger)
    rule_snapshot: Mapped[list] = mapped_column(JSON)


class IdempotencyRequest(Record, Base):
    __tablename__ = "idempotency_requests"
    __table_args__ = (
        UniqueConstraint("user_id", "request_key"),
        ForeignKeyConstraint(["execution_id", "user_id"], ["executions.id", "executions.user_id"]),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    request_key: Mapped[str] = mapped_column(String(120))
    fingerprint: Mapped[str] = mapped_column(String(64))
    execution_id: Mapped[UUID]


class TransferIntent(Record, Base):
    __tablename__ = "transfer_intents"
    __table_args__ = (
        ForeignKeyConstraint(["execution_id", "user_id"], ["executions.id", "executions.user_id"]),
        CheckConstraint("amount_kobo > 0 AND fee_kobo >= 0", name="ck_transfer_amount"),
        CheckConstraint("actual_fee_kobo IS NULL OR actual_fee_kobo >= 0", name="ck_transfer_actual_fee"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    execution_id: Mapped[UUID] = mapped_column(index=True)
    provider_reference: Mapped[str] = mapped_column(String(120), unique=True)
    provider_recipient_code: Mapped[str | None] = mapped_column(String(120))
    destination_kind: Mapped[str] = mapped_column(String(16))
    destination_id: Mapped[UUID]
    destination_snapshot: Mapped[dict] = mapped_column(JSON)
    amount_kobo: Mapped[int] = mapped_column(BigInteger)
    fee_kobo: Mapped[int] = mapped_column(BigInteger, default=0)
    actual_fee_kobo: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    failure_code: Mapped[str | None] = mapped_column(String(64))

    @property
    def provider_wallet_reference(self) -> str | None:
        if self.destination_kind == "wallet":
            return self.destination_snapshot.get("provider_wallet_reference")
        return None

    @property
    def requires_provider_confirmation(self) -> bool:
        return self.destination_kind == "beneficiary" or self.provider_wallet_reference is not None


class TransferTransition(Record, Base):
    __tablename__ = "transfer_transitions"

    transfer_id: Mapped[UUID] = mapped_column(ForeignKey("transfer_intents.id"), index=True)
    status: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(String(64))


class Journal(Record, Base):
    __tablename__ = "journals"
    __table_args__ = (
        UniqueConstraint("user_id", "event_key"),
        UniqueConstraint("id", "user_id"),
        UniqueConstraint("reverses_id"),
        ForeignKeyConstraint(["reverses_id", "user_id"], ["journals.id", "journals.user_id"]),
        CheckConstraint("amount_kobo > 0 AND currency = 'NGN'", name="ck_journal_amount"),
        CheckConstraint("debit_account <> credit_account", name="ck_journal_accounts"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    event_key: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(32))
    debit_account: Mapped[str] = mapped_column(String(100))
    credit_account: Mapped[str] = mapped_column(String(100))
    amount_kobo: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    reverses_id: Mapped[UUID | None]


class Job(Record, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("kind", "reference"),
        Index("ix_jobs_due", "status", "run_after"),
        CheckConstraint("attempts >= 0", name="ck_job_attempts"),
    )

    kind: Mapped[str] = mapped_column(String(40))
    reference: Mapped[str] = mapped_column(String(180))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[UUID | None]
    error_code: Mapped[str | None] = mapped_column(String(64))


class ProviderEvent(Record, Base):
    __tablename__ = "provider_events"
    __table_args__ = (UniqueConstraint("provider", "event_key"),)

    provider: Mapped[str] = mapped_column(String(40))
    event_key: Mapped[str] = mapped_column(String(180))
    event_type: Mapped[str] = mapped_column(String(80))
    provider_reference: Mapped[str] = mapped_column(String(120))
    payload: Mapped[dict] = mapped_column(JSON)
