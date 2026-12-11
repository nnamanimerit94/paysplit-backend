"""Check the hosted runtime credential without committing test records or sending provider requests."""
import os
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import uuid4

from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.db import Database
from app.finance import FinanceService, claim_jobs, enqueue_job, finish_job, record_provider_event
from app.main import create_app
from app.models import CollectionAccount, Job, SplitRule, User, Wallet
from provision_runtime import ROLE, TABLES


def check(url, token):
    db = Database(url)
    marker = uuid4().hex
    with db.engine.connect() as connection:
        with connection.begin() as outer:
            role, database, revision = connection.execute(text(
                "SELECT current_user, current_database(), (SELECT version_num FROM public.alembic_version)"
            )).one()
            assert (role, database, revision) == (ROLE, "postgres", "0005")
            assert connection.execute(text(
                "SELECT NOT rolsuper AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolreplication "
                "AND NOT rolbypassrls AND NOT rolinherit FROM pg_roles WHERE rolname=current_user"
            )).scalar_one()
            assert not connection.execute(text("SELECT has_schema_privilege('public', 'CREATE')")).scalar_one()
            for table, columns in TABLES.items():
                r, i, destructive, full_update, allowed = connection.execute(text("""
                    SELECT has_table_privilege(:table, 'SELECT'), has_table_privilege(:table, 'INSERT'),
                           has_table_privilege(:table, 'DELETE,TRUNCATE,TRIGGER,REFERENCES'),
                           has_table_privilege(:table, 'UPDATE'),
                           ARRAY(SELECT a.attname FROM pg_attribute a
                                 WHERE a.attrelid=CAST(:table AS regclass) AND a.attnum>0 AND NOT a.attisdropped
                                 AND has_column_privilege(a.attrelid,a.attnum,'UPDATE'))
                """), {"table": f"public.{table}"}).one()
                assert r and i == (table != "alembic_version") and not destructive and not full_update
                assert set(allowed) == set(columns)
            application = Database(url)
            application.engine.dispose()
            application.session = sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
            with application.session.begin() as session:
                user = User(auth_subject=marker, kyc_status="verified", kyc_tier="sandbox_verified", payday=1)
                session.add(user)
                session.flush()
                owner = user.id
                wallet = Wallet(user_id=owner, name="Runtime fixture")
                session.add_all([wallet, CollectionAccount(
                    user_id=owner, provider="hepaid", provider_account_id=marker, account_number=marker,
                    account_name="Runtime fixture", bank_name="Fixture",
                )])
                session.flush()
                session.add(SplitRule(user_id=owner, wallet_id=wallet.id, name="Fixture",
                                      kind="fixed", amount_kobo=20, status="active"))
                enqueue_job(session, f"check_{marker[:20]}", marker)
            finance = FinanceService(application, {"sandbox_verified": 1000})
            received = finance.record_pay_in(provider="hepaid", provider_account_id=marker, provider_reference=marker,
                                             amount_kobo=100, currency="NGN", received_at=datetime.now(UTC))
            execution = finance.execute(owner, cycle_id=received.cycle_id)
            assert execution.status == "completed"
            assert finance.balance(owner)["savings_kobo"] == 20
            event = record_provider_event(application, provider="hepaid", event_key=marker,
                                          event_type="test.fixture", provider_reference=marker, payload={})
            assert event.provider_reference == marker
            job, = claim_jobs(application, kinds=[f"check_{marker[:20]}"])
            assert finish_job(application, job.id, job.lease_token)
            outer.rollback()
    with db.session() as session:
        assert session.scalar(select(User).where(User.auth_subject == marker)) is None
        assert session.scalar(select(Job).where(Job.reference == marker)) is None
    db.engine.dispose()
    print("Runtime role, exact grants, ledger, lease and rollback verified.")

    app = create_app(Settings(database_url=url, supabase_url=""))
    with patch.dict(os.environ, {"DISPATCH_TOKEN": token}), patch("app.money.drain", return_value=0) as drain:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
            assert client.get("/ready").status_code == 200
            path = "/api/v1/internal/dispatch"
            assert client.post(path).status_code == 401
            assert client.post(path, headers={"Authorization": "Bearer invalid"}).status_code == 401
            assert not drain.called
            response = client.post(path, headers={"Authorization": f"Bearer {token}"})
            assert response.status_code == 200 and response.json() == {"claimed": 0}
            assert drain.call_count == 1
    print("Readiness and scheduler authentication verified. Dispatch used a dry-run handler.")


if __name__ == "__main__":
    try:
        runtime = dotenv_values(".env.runtime", interpolate=False)
        check(runtime["DATABASE_URL"], runtime["DISPATCH_TOKEN"])
    except Exception as error:
        print("Runtime check stopped:", type(error).__name__)
        raise SystemExit(1) from None
