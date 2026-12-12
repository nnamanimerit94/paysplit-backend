# PaySplit reviewer notes

**Verification snapshot:** The hosted API at https://paysplit-backend-three.vercel.app uses the verified restricted PostgreSQL role. The full sandbox salary-to-payout flow remains pending.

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

- **Local PostgreSQL 18:** 113 tests passed with one Starlette TestClient deprecation warning. Tests exercise allocation, cross-user authorization, refund and provisioning races, signed ingress, and ledger immutability. Provider response and SMTP transport fixtures exercise local behavior.
- **Hosted Supabase PostgreSQL 17.12:** Both poolers report revision `0005` and no migration drift was detected. The scoped runtime login passed grant, ledger transaction, job lease, rollback and readiness checks. Scheduler authentication passed a dry run.
- **Provider checks:** HePaid accepted the test secret and read requests for virtual accounts, wallets, balances and transfers. ZeptoMail accepted relay authentication over TLS. Prembly accepted both sandbox liveness and BVN face matching. Genuine Supabase ES256 access tokens passed the local and hosted API checks. Its protected route smoke verified ownership, unauthorized admin denial, Prembly persistence, audit evidence and financial gates. Altered and expired tokens and issuer or audience mismatches were rejected. Supabase confirms the configured test account exists and has an email confirmation timestamp. Dedicated salary provisioning, a payout funded by a simulator credit, signed callback delivery, and Auth and application inbox delivery remain outstanding.
- **Known release gaps:** Admin salary testing records a sandbox request and matches an independently verified pay-in after a manual simulator handoff. Automated provider initiation is pending. Wallet-to-salary return awaits approval of the provider operating model and is not exposed in the API. Hosted scheduler recovery and the complete live demo remain pending.

**Deployed API.** The [Vercel Production origin](https://paysplit-backend-three.vercel.app) returned HTTP 200 for health, database readiness, Swagger UI and OpenAPI on December 11, 2026. The hosted OpenAPI matched its 40-path export at deployment. The [current local export](openapi.json) adds an unpublished root endpoint. Database statement counters associated hosted readiness with the restricted Supabase role, and a direct read under that role confirmed schema revision 0005. The candidate observed Ready on Hobby for `main` at `eddedf2`, a successful Python 3.14 build and HTTP 200 from the Supabase JWKS endpoint in the Vercel logs. The inspected 30-minute log window showed zero warnings, errors or fatal events. Four concurrent readiness probes returned 200. Cold starts remain unmeasured. The hosted dispatcher and HePaid callback returned 503 during unconfigured probes. See the [verification log](progress.md#first-vercel-production-verification), [deployment runbook](deployment.md) and [requirements matrix](requirements-matrix.md) for scope and remaining gates.

Codex and native specialist subagents assisted with implementation and review within the candidate's authorized assessment scope.


**Hosted protection and KYC.** The genuine customer token returned 200 on protected reads. The altered token returned 401, customer admin requests returned 403 and a known foreign wallet returned 404. Hosted Prembly BVN face matching and liveness returned 202 and persisted both evidence references plus a queued verification notice. Split preview was denied before KYC and still held with the tier cap unset after KYC. Collection and provider-backed savings returned 503 while unconfigured. The smoke created no financial records. Actual recovery email, application email, signed HePaid events, simulator funding and scheduler recovery remain release gates. [Verification log](progress.md#hosted-supabase-session-and-prembly-sandbox-evidence)


**HePaid release readiness.** The live provider product read accepted the configured test-mode secret again. Official documentation identifies the [HePaid Test Console](https://hepaid-console-dev-14573850302.europe-west1.run.app) and a simulator example for Wema test wallets. Candidate console membership and the relevant dedicated-account simulator route still need confirmation. See the [operator checklist](HEPAID_FEASIBILITY.md#candidate-checklist-for-the-first-hosted-hepaid-settlement). Relay TLS authentication and rollback-only scheduler checks passed. Hosted delivery and recovery remain open.


**Hosted session refresh.** Supabase returned HTTP 200 for an authorized refresh and issued a replacement token pair. PaySplit returned HTTP 200 for the same user before and after. Recovery email and application delivery are pending sender and redirect confirmation. [Verification log](progress.md#verified-supabase-refresh-and-email-hold)


**Publication preflight.** The complete suite passed 103 tests on an isolated PostgreSQL 18.7 test database, with zero skips and the existing Starlette TestClient deprecation warning. Alembic reported no schema drift. The local recovery harness passed a loopback callback smoke without sending email. Hosted dispatcher probes still returned 503 at the configuration gate. [Verification log](progress.md#publication-preflight-on-postgresql-18)

**Payment fallback status.** The organizer HePaid console remains inaccessible to the candidate. Paystack Test Bank returned an explicit feature-entitlement denial. Flutterwave v4 is the leading independent feasibility candidate. Sandbox salary funding, signed delivery, availability and payout settlement remain outstanding. [Provider evidence](PAYMENT_FALLBACK.md)

The candidate also attempted independent HePaid Test Console registration and reported that self-signup is closed. The local Flutterwave v4 adapter implements eligibility evidence reads and raw-body signature verification. An isolated candidate sandbox created a synthetic customer and static NGN account. Authenticated read-back and same-key replay succeeded. The provider wallet was unchanged and the account had no linked charges. Salary and payout are unverified. [Fallback checkpoint](PAYMENT_FALLBACK.md#flutterwave-implementation-checkpoint)

**Flutterwave evidence deployment.** GitHub CI and Vercel succeeded for `8458ed4`. Health and readiness returned 200. The configured Test receiver returned 401 for unsigned and incorrectly signed requests. Flutterwave resend returned 404 because it could not find a webhook endpoint. Actual signed delivery remains pending. The provider returned a succeeded static-account test charge and an independently verified successful simulated payout, with no demonstrated wallet balance movement or linkage between those scenarios. The receiver stores evidence only. [Detailed evidence](PAYMENT_FALLBACK.md#hosted-flutterwave-receiver-and-observed-sandbox-scenarios)

**HePaid API-only reassessment.** The supplied Test key passed product, bank directory and NGN balance reads, with positive organization availability and zero outbound in transit. API account provisioning is documented separately from console-only webhook setup in the public contract. PaySplit owns no HePaid fixture account yet. Candidate salary-to-wallet linkage, signed delivery and actual payout acceptance remain unverified. [Read-only evidence](HEPAID_FEASIBILITY.md#read-only-reinvestigation-after-the-api-only-lead)

**HePaid DVA attempt.** The single approved Test creation returned HTTP 422, followed by exact-reference HTTP 404. No account was bound and no balance change was observed. HePaid is the primary candidate, with Flutterwave retained as fallback. The simulator rail and payout remain unverified. [Evidence and polling design](HEPAID_FEASIBILITY.md#primary-integration-and-single-approved-dva-attempt)

**December 12 email and release readiness.** The candidate observed delivery of a Supabase dashboard password recovery message through the configured ZeptoMail sender at 03:25 WAT. The candidate also confirmed separate PaySplit app notification delivery after SMTP accepted the message from an isolated local outbox. Genuine Windows-only PKCE recovery passed, including password change, baseline rejection and hosted access with the replacement session. The published PostgreSQL suite passed 126 tests with no skips and no migration drift. Probe-only scheduler support passed local regression. The hosted queue remains paused. [Evidence and deployment plan](deployment.md#final-publication-and-dashboard-checklist)

The December 12 release `a05622ac` deploys the HePaid funding and savings finality holds. GitHub CI succeeded, and the hosted 41-path OpenAPI matches the published release. The safety regressions used local fixtures. Provider settlement and hosted scheduler processing remain unverified. See the [security test report](SECURITY_TEST_REPORT.md) and [test inventory](TEST_INVENTORY.md).

**Final candidate.** The manual split preview binding and bounded database pool passed the full 137-case PostgreSQL run locally. Published Vercel evidence remains associated with `a05622ac` until candidate deployment is explicitly approved and verified. Direct probe-only dispatch completed once, the cron test remains unverified and scheduling is off. See the [security report](SECURITY_TEST_REPORT.md#final-candidate-review) and [demo checklist](demo.md#final-submission-checklist).

**Final production verification.** GitHub CI and Vercel succeeded for `ca6ed61`. Hosted OpenAPI exactly matched the committed export. The refreshed synthetic user authenticated, customer admin access returned 403, and a new manual split without confirmation returned 422. Hosted preview remained gated by the unconfigured verified tier. The funded and stale cases have local PostgreSQL evidence. [Release verification](progress.md#release-ca6ed61-and-hosted-acceptance)

## Submission handoff

The repository and deployed backend are public. Start with the README, live Swagger and API examples. The final acceptance matrix grades all 33 functional requirements and separates hosted evidence, isolated PostgreSQL results, incomplete verification and external blockers. The demonstrated 3:53 release walkthrough covers published `ca6ed61`. The final local candidate adds bounded API bodies and owner-scoped beneficiary detail fields and passed 141 isolated PostgreSQL tests. The release still requires approval before publishing that follow-up. [Live Swagger](https://paysplit-backend-three.vercel.app/docs) · [API examples](api-examples.md) · [Tool choices](tool-choices.md) · [Requirements](requirements-matrix.md)
