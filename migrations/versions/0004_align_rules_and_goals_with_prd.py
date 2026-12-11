"""Store rule priority and status, goal details, and execution source.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("first_name", sa.String(80)))
    op.add_column("users", sa.Column("last_name", sa.String(80)))
    op.add_column("users", sa.Column("country_code", sa.String(2)))
    op.add_column("users", sa.Column("phone_number", sa.String(32)))
    op.add_column("users", sa.Column("notification_preferences", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("wallets", sa.Column("category", sa.String(32), nullable=False, server_default="other"))
    op.add_column("wallets", sa.Column("target_kobo", sa.BigInteger(), sa.CheckConstraint("target_kobo > 0")))
    op.add_column("wallets", sa.Column("description", sa.String(500)))
    op.add_column("beneficiaries", sa.Column("category", sa.String(32), nullable=False, server_default="other"))
    op.add_column("beneficiaries", sa.Column("bank_name", sa.String(120)))
    op.add_column("beneficiaries", sa.Column("account_name", sa.String(160)))
    op.add_column("beneficiaries", sa.Column("narration", sa.String(140)))
    op.add_column("split_rules", sa.Column(
        "priority", sa.Integer(), sa.CheckConstraint("priority BETWEEN 1 AND 10"), nullable=False, server_default="10",
    ))
    op.add_column("split_rules", sa.Column(
        "status", sa.String(16), sa.CheckConstraint("status IN ('active', 'paused', 'draft')"),
        nullable=False, server_default="active",
    ))
    op.add_column("executions", sa.Column(
        "trigger_source", sa.String(16),
        sa.CheckConstraint("trigger_source IN ('legacy', 'manual', 'automatic')"),
        nullable=False, server_default="legacy",
    ))


def downgrade() -> None:
    op.drop_column("executions", "trigger_source")
    op.drop_column("split_rules", "status")
    op.drop_column("split_rules", "priority")
    op.drop_column("beneficiaries", "narration")
    op.drop_column("beneficiaries", "account_name")
    op.drop_column("beneficiaries", "bank_name")
    op.drop_column("beneficiaries", "category")
    op.drop_column("wallets", "description")
    op.drop_column("wallets", "target_kobo")
    op.drop_column("wallets", "category")
    op.drop_column("users", "notification_preferences")
    op.drop_column("users", "phone_number")
    op.drop_column("users", "country_code")
    op.drop_column("users", "last_name")
    op.drop_column("users", "first_name")
