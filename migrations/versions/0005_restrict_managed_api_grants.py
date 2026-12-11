"""Restrict managed API roles on PaySplit tables.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

# Resolved at this revision, independent of future ORM model changes.
TABLES = (
    "alembic_version", "beneficiaries", "collection_accounts", "executions",
    "idempotency_requests", "jobs", "journals", "kyc_checks", "notifications",
    "pay_cycles", "pay_in_refunds", "pay_ins", "provider_events", "split_rules",
    "transfer_intents", "transfer_transitions", "users", "wallets",
)


def upgrade() -> None:
    if op.get_context().dialect.name != "postgresql":
        return
    tables = ", ".join(f'public."{table}"' for table in TABLES)
    op.execute(f"REVOKE ALL PRIVILEGES ON TABLE {tables} FROM PUBLIC")
    for role in ("anon", "authenticated", "service_role"):
        # These roles exist in Supabase, while development PostgreSQL may omit them.
        op.execute(f"""
            DO $revoke$
            BEGIN
                IF EXISTS (SELECT FROM pg_roles WHERE rolname = '{role}') THEN
                    REVOKE ALL PRIVILEGES ON TABLE {tables} FROM "{role}";
                END IF;
            END
            $revoke$
        """)


def downgrade() -> None:
    # Historic grants differ by project. Reverting must not re-expose financial tables.
    pass
