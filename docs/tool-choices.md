# PaySplit tool choices

PaySplit is a backend-only assessment implementation. The choices below reflect the published application and verified sandbox evidence. The [requirements matrix](requirements-matrix.md) tracks remaining acceptance gaps.

## API and financial data

| Choice | Why it fits | Trade-off and limits |
| --- | --- | --- |
| **Python 3.14, FastAPI and Pydantic** | Python keeps provider adapters and financial logic readable. FastAPI supplies dependency injection, routing and generated OpenAPI. Pydantic validates request shapes, field bounds and types at the API boundary. | A larger framework such as Django would provide more built-in tooling. PaySplit implements its own ownership checks, worker orchestration and accounting rules. Request validation alone cannot establish authorization or provider settlement. |
| **PostgreSQL, SQLAlchemy and Alembic** | PostgreSQL provides transactions, row locks and uniqueness constraints for balances, journals, idempotency and job claims. SQLAlchemy maps application records and owns transaction boundaries. Alembic makes schema and grant changes reproducible. | PostgreSQL adds setup and connection management. SQLite is useful for fast fixtures, while PostgreSQL verifies concurrency and locking. The deployed app uses a restricted role through the Supabase transaction pooler. The application pool bounds connections per process. Aggregate serverless capacity remains unverified. |

## Authentication and identity verification

**Supabase Auth** handles password storage, session refresh and email recovery. FastAPI validates asymmetric JWT signatures against the project JWKS and checks issuer, audience, expiry and session claims. Application queries enforce owner scope and explicit administrator access. The sandbox evidence includes genuine sign-in, refresh, PKCE recovery and protected hosted access. The trade-off is dependence on a managed Auth service and its key and session lifecycle. PaySplit validates access tokens locally. Immediate revocation of already-issued JWTs is unverified, and self-service signup confirmation remains a separate acceptance gap. [Provider and recovery evidence](PROVIDER_SETUP.md) · [Security verification](SECURITY_TEST_REPORT.md)

**Prembly** is the deployed KYC provider for the assessment. Its allowlisted test flow supplied verifiable sandbox results for BVN face match and liveness, and PaySplit persisted normalized status and opaque evidence references. Dojah's hosted widget would reduce client integration work, and its adapter remains available. Equivalent EasyOnboard entitlement and an approved end-to-end liveness fixture were not established for the assessment. Prembly sandbox fixtures demonstrate compatibility and application eligibility checks. The separate NIN path and real-world identity assurance remain outside the verified evidence. [KYC setup and evidence](PROVIDER_SETUP.md)

## Payment providers

| Provider | Decision and evidence |
| --- | --- |
| **HePaid** | Primary integration because the assessment supplied Test access and the API documents virtual accounts, transactions and transfers. Authenticated product and balance reads worked. Dedicated Wema account creation returned HTTP 422, and exact-reference lookup returned 404. PaySplit preserved the reconciliation guard. An accepted synthetic identity and transaction-specific spendable funding are still required. The shared merchant balance alone cannot prove an individual salary credit or its settlement. |
| **Paystack** | Investigated because of its Nigerian virtual-account API and documented Test Bank. Test balance access worked, while the documented DVA providers lookup returned 403 `feature_unavailable` and listed no providers. The merchant entitlement gate remains unresolved. |
| **Flutterwave v4** | Retained as an evidence-only fallback. Its independently accessible sandbox allowed a static account and separate charge and transfer observations. The scenario showed no spendable wallet delta tied to salary, and genuine signed delivery was not observed. The deployed receiver records evidence without financial routing. |
| **Squad** | The simulator is documented, but dynamic accounts are temporary and require merchant profiling in sandbox. Candidate eligibility, settlement and salary-funded transfer were not established. No adapter was added. |

The modular adapter design retains provider-specific verification behind the same ledger and reconciliation rules. Supporting multiple providers adds integration effort, and none of the investigated alternatives established a complete salary-funded payout chain. [HePaid evidence](HEPAID_FEASIBILITY.md) · [Provider comparisons](PAYMENT_FALLBACK.md)

## Email and background jobs

**ZeptoMail SMTP** is the selected email transport because the approved sender and relay worked in the assessment environment. Supabase Auth uses its own SMTP configuration for authentication emails, including recovery. PaySplit app notifications come from a PostgreSQL outbox and are submitted through the application SMTP adapter. A controlled app notification was accepted and independently confirmed in the inbox. SMTP acceptance and local delivery-state persistence are separate steps. If the worker loses the response or crashes between them, retry can duplicate delivery. A stable message identifier helps reconciliation. The held hosted notification remains isolated. [Email and recovery evidence](PROVIDER_SETUP.md)

**PostgreSQL durable jobs and GitHub Actions** keep work in the same transactional store as the ledger. Leases, bounded claims and retry state let another worker recover interrupted work. A broker or Redis would add operational capacity but also a second service and a database-to-queue consistency problem. GitHub Actions supplies an external wake-up because the Vercel function is request-driven. A genuine direct hosted dispatch completed one inert probe and a repeat claimed zero, with tracked financial and notification state unchanged. Automatic GitHub cron remains unverified. The workflow opt-in is disabled and Vercel remains in probe-only mode. [Scheduler evidence](deployment.md#observed-scheduler-result)

## Hosting and verification

| Choice | Why it fits | Trade-off and limits |
| --- | --- | --- |
| **Vercel Hobby** | GitHub-connected HTTPS hosting for FastAPI met the assessment's free-host constraint. Supabase PostgreSQL keeps state outside the function process. | Functions are request-driven and native Hobby cron has constrained timing. A separate scheduler is needed for the planned cadence. Published health and readiness are verified. Confirmed cold-start and cross-instance pool measurements remain open. |
| **Docker and Docker Compose** | A disposable PostgreSQL service makes the local environment reproducible. GitHub Actions also supplies a PostgreSQL container for migration and regression checks. Vercel uses its Python deployment path. | Docker adds local tooling and resource requirements. The CI PostgreSQL image uses a mutable major-version tag. |
| **pytest** | One runner covers unit cases, controlled HTTP fixtures, authorization and real PostgreSQL races, rollback and ledger invariants. The final isolated run passed 141 cases. | Mocked provider responses exercise application behavior. Genuine sandbox probes remain separate evidence for provider behavior. |
| **Gitleaks and pip-audit** | CI runs redacted Git history scanning with a digest-pinned Gitleaks image. A separate pip-audit run checked 35 pinned Python entries with no known advisory matches at scan time. | Secret scanners can miss values and advisories only cover known issues. Dependency versions are pinned without hashes. The audit does not cover OS packages or container images. |

[Deployment](deployment.md) · [CI configuration](../.github/workflows/ci.yml) · [Test inventory](TEST_INVENTORY.md) · [Security report](SECURITY_TEST_REPORT.md)

## AI-assisted engineering and human supervision

Codex assisted implementation, source review, testing and documentation. Specialist agents provided bounded reviews, including financial integrity, deployment and scheduler safety, and requirements evidence. The lead reconciled their findings with source and test output. The candidate supervised scope and provider choices, supplied or configured private sandbox access, verified dashboard and inbox observations, and approved consequential tests and publication. AI-generated suggestions, fixture results, provider replies and hosted behavior were tracked as separate forms of evidence. This sped up review and documentation while still requiring independent checks for correctness and provider claims.
