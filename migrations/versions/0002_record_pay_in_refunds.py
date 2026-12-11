"""Record verified pay-in refunds and preserve the original credit.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pay_in_refunds",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("pay_in_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("provider_refund_reference", sa.String(120), nullable=False),
        sa.Column("amount_kobo", sa.BigInteger(), nullable=False),
        sa.Column("available_debit_kobo", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "amount_kobo > 0 AND available_debit_kobo BETWEEN 0 AND amount_kobo AND currency = 'NGN'",
            name="ck_payin_refund_amount",
        ),
        sa.ForeignKeyConstraint(["pay_in_id", "user_id"], ["pay_ins.id", "pay_ins.user_id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.UniqueConstraint("provider", "provider_refund_reference"),
    )
    op.create_index("ix_pay_in_refunds_user_id", "pay_in_refunds", ["user_id"])
    op.create_index("ix_pay_in_refunds_pay_in_id", "pay_in_refunds", ["pay_in_id"])
    if op.get_context().dialect.name == "postgresql":
        op.execute("""
            CREATE TRIGGER pay_in_refunds_append_only
            BEFORE UPDATE OR DELETE OR TRUNCATE ON pay_in_refunds
            FOR EACH STATEMENT EXECUTE FUNCTION reject_journal_mutation()
        """)


def downgrade() -> None:
    op.drop_table("pay_in_refunds")
