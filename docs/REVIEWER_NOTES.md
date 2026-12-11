# PaySplit reviewer notes

**Verification snapshot:** The API, migrations and local regression suite are available for review. Hosted PostgreSQL is verified. The public API URL and end-to-end provider evidence are pending.

## Architectural decisions and trade-offs

| Decision | Problem solved and trade-off |
|---|---|
| **FastAPI modular monolith** | Pydantic validates HTTP inputs and FastAPI generates OpenAPI for independent web and mobile clients. SQLAlchemy and Alembic make schema and transaction boundaries explicit. Pytest covers the API and the finance engine without requiring separate services. API and worker share a release, which simplifies this assessment but couples their scaling. [App entry point](../app/main.py) · [Database adapter](../app/db.py) · [Migrations](../migrations/versions/) |
| **PostgreSQL for ledger, concurrency and jobs** | Docker Compose provides local PostgreSQL with the same locking model as hosted Supabase PostgreSQL. One transaction commits reservations, execution records and jobs. The worker claims rows with `FOR UPDATE SKIP LOCKED` and uses expiring leases. This avoids a database-to-broker consistency gap. PostgreSQL and the scheduler still need capacity and availability appropriate to the workload. [Finance service](../app/finance.py) · [Dispatch workflow](../.github/workflows/dispatch.yml) |
| **Exact allocations and internal Wallets** | NGN amounts use integer kobo and percentages use basis points. Rules are evaluated by priority, then creation time and ID. The original eligible salary is the percentage base. A rule that cannot be funded in full is recorded as skipped and later rules are evaluated. Internal Wallets are ledger destinations holding allocations of provider-backed funds. This supports multiple goals without provisioning a separate provider account for each one. [Planner and ledger](../app/finance.py) · [Finance tests](../tests/test_finance.py) |
| **Managed identity and a separate application login** | Supabase Auth handles account credentials and sessions. FastAPI validates JWT signature, issuer, audience and expiry using project JWKS, then scopes queries by owner. An explicit server-side allowlist protects admin endpoints. The deployed runtime credential is separated from the migration role, with table and column grants. Migration `0005` revokes broad managed API role grants on PaySplit tables. This trades self-hosted identity and database operations for managed service and email availability dependencies. [Auth](../app/auth.py) · [Admin](../app/admin.py) · [Runtime grants](../scripts/provision_runtime.py) · [Grant migration](../migrations/versions/0005_restrict_managed_api_grants.py) |
| **Sandbox provider adapters** | HePaid is the organizer-supplied payment candidate, with documented test collection accounts, verification and transfers. The adapter uses a fixed test origin, and Paystack remains available in the code. Dojah is the configured default KYC path. Prembly is an opt-in Nigerian sandbox path that requires separate face-bound ID and liveness results. ZeptoMail uses the organizer-supplied TLS SMTP relay, with Resend retained for compatible setups. Vercel is prepared for FastAPI and direct SMTP, with optional GitHub Actions wake-ups. Provider entitlements, signer configuration, actual email delivery and hosted scheduling still require live checks. [Provider adapters](../app/providers.py) · [HePaid](../app/hepaid.py) · [Prembly](../app/prembly.py) · [SMTP](../app/email_transport.py) |

### Financial and security controls

- Manual and automatic execution share the same transaction and one-execution-per-cycle constraint. Owner and account locks serialize reservations. Journal rows record equal debit and credit amounts, and PostgreSQL prevents changes to posted rows. Skipped rules and explicit reversals preserve the original execution history. [Models](../app/models.py) · [Finance service](../app/finance.py)
- Signed webhooks are checked before parsing and deduplicated before acknowledgement. Provider read-back must match the reference, amount, currency and destination. The worker stores a stable reference and commits the submission boundary before sending. An unknown outcome retains the reservation for verification. Verify-only recovery and the provisioning guard avoid duplicate provider submissions. [Webhook routes](../app/money.py) · [Worker](../app/runtime.py) · [Recovery](../app/reconcile.py) · [Provisioning](../app/provisioning.py)
- Test keys and scheduler credentials stay server-side. Scoped database grants, owner predicates, masked beneficiary data and signature-verified event handling protect the application data path. [Application routes](../app/api.py) · [Runtime verification](../scripts/check_runtime.py)

## Reviewer setup

From the repository root, use Python 3.14 and Docker Compose. The checked-in sample settings use a loopback-only PostgreSQL instance. Start with a fresh Compose database or adjust the local settings to match your existing instance.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
docker compose up -d --wait db
export DATABASE_URL="$(python -c 'from dotenv import dotenv_values; print(dotenv_values(".env")["DATABASE_URL"])')"
python -m alembic upgrade head
python -m alembic current
python -m alembic check
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The export loads the local URL without displaying it. Keep hosted migration and runtime connections separate.

Local endpoints are [health](http://127.0.0.1:8000/health), [readiness](http://127.0.0.1:8000/ready), [Swagger UI](http://127.0.0.1:8000/docs) and [OpenAPI JSON](http://127.0.0.1:8000/openapi.json). Protected routes require an access token from the configured Supabase project. Real provider setup is in the [provider guide](PROVIDER_SETUP.md).

### Tests

```bash
python -m pytest -q
```

To include PostgreSQL concurrency and immutability checks, set `TEST_DATABASE_URL` to a dedicated disposable PostgreSQL database. These tests write synthetic records, so keep it separate from the application and hosted databases.

```bash
DATABASE_URL="$TEST_DATABASE_URL" python -m alembic upgrade head
DATABASE_URL="$TEST_DATABASE_URL" python -m alembic check
python -m pytest -q --tb=short
```

## Verification and limitations

- **Local PostgreSQL 18:** 103 tests passed with one Starlette TestClient deprecation warning. Tests exercise allocation, cross-user authorization, refund and provisioning races, signed ingress, and ledger immutability. Provider response and SMTP transport fixtures exercise local behavior.
- **Hosted Supabase PostgreSQL 17.12:** Both poolers report revision `0005` and no migration drift was detected. The scoped runtime login passed grant, ledger transaction, job lease, rollback and readiness checks. Scheduler authentication passed a dry run.
- **Provider checks:** HePaid accepted the test secret and read requests for virtual accounts, wallets, balances and transfers. ZeptoMail accepted relay authentication over TLS. Prembly accepted both sandbox liveness and BVN face matching. A genuine Supabase ES256 access token passed the local API’s JWKS and claims checks. Its protected route smoke verified ownership, unauthorized admin denial, Prembly persistence, audit evidence and financial gates. Altered and expired tokens and issuer or audience mismatches were rejected. Supabase confirms the configured test account exists and has an email confirmation timestamp. Dedicated salary provisioning, a payout funded by a simulator credit, a hosted session through PaySplit, signed callback delivery, and Auth and application inbox delivery remain outstanding.
- **Known release gaps:** Admin salary testing records a sandbox request and matches an independently verified pay-in after a manual simulator handoff. Automated provider initiation is pending. Wallet-to-salary return awaits approval of the provider operating model and is not exposed in the API. Hosted scheduler recovery and the complete live demo remain pending.

**Deployed API, hosted Swagger UI and hosted OpenAPI JSON:** Pending a verified public deployment. The checked-in [OpenAPI export](openapi.json) has 40 paths and matches the local application. See the [deployment runbook](deployment.md), [verification log](progress.md) and [requirements matrix](requirements-matrix.md) for evidence and remaining gates.

Codex and native specialist subagents assisted with implementation and review within the candidate's authorized assessment scope.
