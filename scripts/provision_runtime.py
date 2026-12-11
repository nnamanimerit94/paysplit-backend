"""Provision a sandbox runtime login and write its secrets to ignored .env.runtime."""
import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from sqlalchemy.engine import make_url

ROLE = "paysplit_runtime"
TABLES = {
    "alembic_version": (), "beneficiaries": ("name", "category", "narration", "archived_at"),
    "collection_accounts": ("available_kobo", "reserved_kobo", "status"),
    "executions": ("status",), "idempotency_requests": (), "journals": (), "kyc_checks": ("status",),
    "jobs": ("status", "attempts", "run_after", "lease_until", "lease_token", "error_code", "payload"),
    "notifications": ("provider_delivery_id",),
    "pay_cycles": ("expected_salary_kobo", "income_kobo", "executed_at"),
    "pay_in_refunds": (), "pay_ins": ("cycle_id",), "provider_events": (),
    "split_rules": ("name", "kind", "amount_kobo", "percentage_bps", "wallet_id", "beneficiary_id",
                    "priority", "status", "archived_at"),
    "transfer_intents": ("status", "failure_code", "provider_recipient_code", "actual_fee_kobo"),
    "transfer_transitions": (),
    "users": ("first_name", "last_name", "country_code", "phone_number", "notification_preferences",
              "kyc_status", "kyc_tier", "payday", "expected_salary_kobo"),
    "wallets": ("name", "currency", "category", "target_kobo", "description", "archived_at", "provider_wallet_reference"),
}


def connect(url):
    return psycopg.connect(host=url.host, port=url.port, dbname=url.database, user=url.username,
                           password=url.password, sslmode="require", connect_timeout=8, prepare_threshold=None)


def main():
    remote = dotenv_values(".env.remote", interpolate=False)
    project = urlsplit(dotenv_values(".env", interpolate=False)["SUPABASE_URL"]).hostname
    if not project or not project.endswith(".supabase.co"):
        raise ValueError("Unexpected Supabase project URL")
    project_ref = project.split(".")[0]
    session = make_url(remote["SUPABASE_SESSION_POOLER_URL"])
    transaction = make_url(remote["SUPABASE_TRANSACTION_POOLER_URL"])
    for url, port in ((session, 5432), (transaction, 6543)):
        if (not (url.host or "").endswith(".pooler.supabase.com") or url.host != session.host or url.port != port
                or url.database != "postgres" or url.username != f"postgres.{project_ref}"
                or url.query.get("sslmode") != "require"):
            raise ValueError("Unexpected migration connection")
    output = Path(".env.runtime")
    if output.exists():
        raise FileExistsError("Runtime credentials already exist")
    password = secrets.token_urlsafe(48)
    token = secrets.token_urlsafe(48)
    runtime = transaction.set(username=f"{ROLE}.{project_ref}", password=password)
    temporary = output.with_suffix(".runtime.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    provisioned = False
    try:
        with os.fdopen(descriptor, "w") as file:
            file.write(f"DATABASE_URL='{runtime.render_as_string(hide_password=False)}'\nDISPATCH_TOKEN='{token}'\n")
            file.flush()
            os.fsync(file.fileno())
        with connect(session) as conn:
            if conn.execute("SELECT current_database(), current_schema()").fetchone() != ("postgres", "public"):
                raise ValueError("Unexpected database or schema")
            if conn.execute("SELECT version_num FROM public.alembic_version").fetchone() != ("0005",):
                raise ValueError("Unexpected remote schema revision")
            if conn.execute("SELECT EXISTS (SELECT FROM pg_roles WHERE rolname=%s)", (ROLE,)).fetchone()[0]:
                raise ValueError("Runtime role already exists")
            name = sql.Identifier(ROLE)
            verifier = conn.pgconn.encrypt_password(password.encode(), ROLE.encode(), b"scram-sha-256").decode()
            conn.execute(sql.SQL(
                "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD {}"
            ).format(name, sql.Literal(verifier)))
            conn.execute(sql.SQL("GRANT CONNECT ON DATABASE postgres TO {}").format(name))
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(name))
            for table, columns in TABLES.items():
                qualified = sql.Identifier("public", table)
                verbs = sql.SQL("SELECT") if table == "alembic_version" else sql.SQL("SELECT, INSERT")
                conn.execute(sql.SQL("GRANT {} ON TABLE {} TO {}").format(verbs, qualified, name))
                if columns:
                    names = sql.SQL(", ").join(map(sql.Identifier, columns))
                    conn.execute(sql.SQL("GRANT UPDATE ({}) ON TABLE {} TO {}").format(names, qualified, name))
        provisioned = True
        temporary.replace(output)
        print("Scoped runtime role created and secrets saved privately.")
    finally:
        if not provisioned:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Do not print SQL errors, connection strings or credential values.
        print("Runtime provisioning stopped:", type(error).__name__)
        raise SystemExit(1) from None
