"""Bind savings wallets to independently provisioned provider wallets.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("wallets", sa.Column("provider_wallet_reference", sa.String(120)))
    op.create_index(
        "ix_wallets_provider_wallet_reference", "wallets", ["provider_wallet_reference"], unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_wallets_provider_wallet_reference", table_name="wallets")
    op.drop_column("wallets", "provider_wallet_reference")
