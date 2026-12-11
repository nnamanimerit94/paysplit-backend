# Milestone status

Historical assessment AI-use hold. The candidate first approved foundation implementation, then directed a pause on autonomous assessment implementation until permitted assistance is confirmed. Active implementation agents were stopped. Preserve the current draft locally pending that decision. No public deployment, provider-account action, push or submission took place.

The pre-pause run applied migrations to the isolated PostgreSQL 18 app database and Alembic reported no new upgrade operations. The full test invocation reported 23 passed and nine setup errors because it directed PostgreSQL finance tests to a separate unmigrated test database. Future verification must migrate both isolated databases using the same revision before using the test URL. These errors leave PostgreSQL concurrency and immutability unverified. Provider adapter tests passed with injected HTTP responses and remain distinct from authenticated provider-sandbox evidence.

Independent QA identified the need to check webhook acknowledgement status, atomic provider-recipient binding, and verified fees. The draft includes local edits in those areas, pending a complete post-pause integration review. Provider readiness and the exact assessment cutoff are still unconfirmed. Review any local documents supplied under `docs/requirements/` against the design and matrix before freezing contracts.

The candidate reported Paystack test setup, pending Dojah onboarding, and Supabase project, pooler, Auth and Data API configuration. Local declarations and ignore rules were checked without displaying credential values. Provider settings and connectivity remain unverified.

## December 10 readiness and 20-hour target

Official submission deadline reported by the candidate is December 12, 2026 at 13:19 Africa/Lagos. The 20-hour implementation target is contingent on assessment permission and mandatory provider access. Three native specialists ran parallel read-only audits. The assessment AI-use hold was still active at this checkpoint.

- Supabase public Auth JWKS returned HTTP 200 and contained an EC P-256 key. Auth settings returned HTTP 200 using the locally configured publishable key and reported email enabled. No hosted user token, signup, password reset or refresh was exercised.
- Both configured Supabase pooler URLs had the expected pooler host family and ports. Both TLS PostgreSQL connection attempts initially failed. No successful hosted SQL query or hosted migration was recorded.
- Paystack accepted a read-only balance request using the configured test key. DVA, pay-in funding linkage, payout, fees and callback remain unverified.
- Backend specialist verified local ES256 signature validation, wrong-audience rejection and cached JWKS use with a generated key and injected response. The main app exposes nine paths and does not mount the draft money router. The specialist rendered twelve additional documented money paths in isolation.
- QA collected 32 tests. No new full suite run. Previous 23 passes and nine PostgreSQL fixture setup errors remain the recorded combined result. Finance identified remaining recovery and reconciliation work for inbound reversals and sweeps, exhausted retries and parked eligible cycles. Internal savings must be reconciled with the authoritative requirement.
- Ninja documents free hosted NIN/BVN fixture checks and signed callbacks, with a simulated liveness score. Candidate-account access, approved non-real selfie inputs and assessor acceptance of that simulation are required before selecting it. Smile ID requires KYC and a funded wallet for sandbox NIN/BVN. Dojah access is pending.

After the hold lifts, prioritize mounting the money router, migrating the exact disposable test DB, and rerunning the baseline. In parallel, resolve managed PostgreSQL connectivity and validate Python runtime, callback reachability and the external scheduler. Prove linked deposit-to-payout funding and confirm KYC and savings semantics before treating the money flow as complete.

A second credential-safe pooler probe classified the failures on both ports as authentication-related. Exact provider errors and credential values were omitted. Compare freshly copied pooler usernames and the database-role password against the saved connection configuration before retrying.

## Authorized implementation resumed

The candidate lifted the AI-assistance hold subject to assessment restrictions. No explicit restrictions were present in the repository materials reviewed. Three native specialists concurrently completed backend route wiring, finance wake-up recovery, and QA/deployment preparation. The lead integrated the KYC wake-up and a verify-only operator transfer recovery command.

The application schema and the isolated PostgreSQL 18 test database were migrated to the same revision. `alembic check` reported no drift. The final integrated `python -m pytest -q --tb=short` run with `TEST_DATABASE_URL` set reported **39 passed**, with one Starlette HTTPX TestClient deprecation warning. This includes real PostgreSQL races and journal immutability tests. The new ingress and operator recovery cases use controlled fixtures. The generated OpenAPI has 21 paths.

Paystack test balance and ledger reads returned 200. Dedicated-account listing and available-provider reads returned 403. No DVA, simulated salary credit, beneficiary transfer, provider-backed savings, signed provider callback or transactional email delivery was verified. Supabase pooler authentication is unresolved and Dojah access is pending. The Vercel runtime and GitHub scheduler are prepared locally. No deployment, push, hosted migration or scheduler activation took place. Remaining engineering gaps include inbound reversals, exhausted deposit-event recovery and provider-side duplicate protection during concurrent collection provisioning.

## Reversal and provisioning hardening

Three native specialist workstreams completed finance, provisioning, and independent QA work. The lead integrated authoritative Paystack processed-refund lookup, atomic multi-refund application, inbox-event redrive and read-only collection recovery. PostgreSQL confirmed migration `0002` at head with no Alembic drift. The complete `python -m pytest -q --tb=short` run against isolated PostgreSQL 18 reported **60 passed** and one Starlette TestClient deprecation warning. The run includes refund/execution and account-provisioning races. Fixture-backed provider tests establish local behavior only. Compose configuration validated without starting hosted services.

Live prerequisites are unchanged. Paystack DVA access, Dojah sandbox, Resend, hosted PostgreSQL credentials and hosted scheduler configuration still require candidate/provider action. The current implementation covers processed refunds. Pre-final refund debits and chargebacks or sweeps remain unverified and lack automated handling. A provisioning response with no confirmed customer code remains blocked for provider reconciliation. Flutterwave and Monnify remain feasibility candidates only.

## Organizer-supplied provider discovery

Retrieved the official HePaid developer index and OpenAPI contract. Paused Paystack and Flutterwave investigation. Added `python -m app.hepaid` for credential-safe read-only test-product verification and added the optional ZeptoMail SMTP path for application notifications. The existing payment and default email behavior remain in place. A variable-presence check found no locally configured HePaid key, webhook signing secret, SMTP password or approved From address at the time of the check. No payment-provider or SMTP credentials were sent.

The isolated PostgreSQL regression suite reported **77 passed** with one TestClient deprecation warning. Alembic reported no schema drift. Earlier rerun exposed a refund fixture reference collision with old persistent test data; the final run used unique fixture references. Local ZeptoMail and HePaid adapter tests used injected responses. Hosted Auth email delivery, application email delivery, and the live HePaid money path remain unverified. [Provider evidence and manual setup](HEPAID_FEASIBILITY.md)

## PRD v1.2 alignment and provider preflight

Read the supplied PRD and general Scope and compared the sanitized Backend Role Brief. Recorded the organizer credential exception and canonical API gap. Implemented PRD priority and skip rules, internal Wallet configuration and ledger-derived balances, profile settings, owner-filtered history and downloadable receipts/statements, split preview, authorized admin oversight and verified salary-test matching. Added an opt-in Prembly sandbox path requiring separate liveness and face-bound identity evidence. No unsupported API credits were introduced. Migration 0004 applies the required schema additions.

The candidate reported HePaid test-secret acceptance, a successful separate-parameter Supabase Session Pooler connection, and saved ZeptoMail Auth settings. The lead independently verified the HePaid test secret and accepted read access to virtual accounts, wallets, balances and transfers. Both saved Supabase URLs still fail from the stored parse and no hosted database change ran. SMTP sender permission, actual delivery, real salary provisioning, simulation, payout, KYC and hosted callbacks remain pending.

The isolated PostgreSQL suite reached **91 passed**, with one Starlette TestClient deprecation warning. Alembic reports `0004 (head)` and no drift. The generated OpenAPI snapshot has 38 public paths. A prior run exposed an outdated refund-race assertion: a refund winning the lock can leave the cycle with an explicit failed all-skipped execution instead of raising. The updated regression checks both valid orderings. Controlled provider and email tests are distinct from live integration evidence.

## Hosted database migration and email relay checkpoint

The candidate provided the working raw password in the ignored settings file. The lead verified both poolers over TLS, corrected the URLs with one encoding pass, and confirmed the intended Supabase PostgreSQL 17.12 database and empty PaySplit migration history. Alembic applied migrations through the Session Pooler, reported no drift, and reported revision 0004 and all expected tables from both poolers.

The application ZeptoMail configuration authenticated over TLS (SMTP 235). No message was sent. Sender authority and delivery remain unverified. HePaid read-only account recovery was implemented and tested locally; live account creation and payouts remain gated on approved fixtures and the test webhook. No public deployment ran.

The deployment preflight found broad inherited table grants on the freshly migrated Supabase schema. A local PostgreSQL rehearsal seeded equivalent roles and grants, applied migration 0005, verified that the grants were gone, and ran **92 passing tests** with one TestClient deprecation warning. Applied 0005 through the hosted Session Pooler after confirming the target again. Both hosted endpoints reported 0005 and zero migration drift, and an effective-grants query verified no SELECT, INSERT, UPDATE or DELETE privileges for the managed API roles across all 17 application tables. The local API smoke against the hosted transaction connection returned health 200, readiness 200 and unauthenticated identity 401. No public deployment occurred. The scoped runtime login and live provider event flow remain release gates.

## Runtime role and deployment preflight

Created the separately scoped hosted runtime login and saved the runtime URL and scheduler token in ignored, owner-only `.env.runtime`. The hosted Transaction Pooler check verified exact table and column grants, confirmed revision 0005, exercised ledger transactions and durable leases under the runtime role, and confirmed rollback left no synthetic rows. Local FastAPI health and readiness passed with the hosted role. Scheduler authentication rejected missing and invalid keys and accepted the generated key with the dispatch handler in dry-run mode. No provider operation or public deployment ran. Vercel configuration and the consolidated candidate checklist are ready. Official HePaid documents confirmed signed webhook setup and the wallet simulator, while candidate-specific approved DVA identity and beneficiary fixtures remain open.

### December 11 consolidated requirements and publication audit

Audited the Backend Role Brief, Project Scope and PRD v1.2. The requirements matrix enumerates FR-01 through FR-33, role-specific gates and the candidate's Figma journey coverage. Direct Figma inspection was unavailable. FR-11 remains conditional on provider support. The authoritative API outline and the open policy decisions are tracked separately.

The publication preflight checked ignored files, candidate paths and local Git objects. The candidate snapshot produced no Gitleaks findings. Four historical local blob matches were from synthetic test fixtures. There are zero reachable commits or reflog commits and no Git remote. Private runtime value comparison produced no candidate or blob matches after excluding the documented loopback-only database example. Repeat the checks on exact final refs before public publication.

Prembly configuration is present locally. The fixture-only preflight rejected the configured non-sandbox key before an HTTP request. A Prembly test secret and acceptance of the strict combined fixture flow remain required. No live KYC, SMTP delivery, HePaid payout or Vercel deployment was recorded in this checkpoint.

Local PostgreSQL regression after finance and user export wiring reported 101 passed and one Starlette TestClient deprecation warning. The execution receipt combines planned amounts with journal-derived actuals. Confirmed salary and settled beneficiary payments now enqueue distinct notifications. The bounded JSON data export uses the authenticated owner, masks beneficiary account numbers and sends private, non-cacheable attachments. Actual email delivery and provider reconciliation remain separate gates.

The final local PostgreSQL run reported 103 passed with the same TestClient warning. The admin profile test passed through both owned profile routes and confirmed audit metadata without personal values. The verification test showed that stage status remains unavailable without persisted evidence. The OpenAPI export now includes 40 paths. No schema change was required.

### December 11 Prembly sandbox proof

The candidate corrected the local sandbox secret. The CLI independently loaded it and accepted both sandbox checks. A second provider-backed run through the local API saved the verified status, sandbox tier, identity and liveness audit references, and one queued verification notice. The local ES256 session was signed by a test issuer for the configured subject. Before KYC the financial preview returned `kyc_required`. After KYC it remained blocked with `kyc_tier_limit_unconfigured` when no tier cap was configured. The unlisted subject was denied. No journal or transfer records were created. A read-only Supabase Auth metadata query confirmed the configured subject exists with a confirmation timestamp. A Supabase-issued session, notification delivery and hosted repeat remain pending. The PostgreSQL suite passed 103 tests with one TestClient deprecation warning.

### Genuine Supabase-issued session

Candidate-reported password grant succeeded with a 3,600-second access token. The local API independently accepted the actual Supabase ES256 JWT after live JWKS validation and verified its issuer, audience, subject and expiry. Absent, altered and expiry cases returned 401. The expiration test advanced the verifier clock past the unmodified signed token's expiration. A wrong issuer or audience also returned 401. The session successfully read its own wallet, a foreign wallet returned 404 and the admin overview returned 403. Real Prembly verification through the same session persisted both stage references and retained the finance eligibility gates. No email was sent and no money moved. PostgreSQL regression passed 103 tests with one TestClient deprecation warning. Hosted repeat, refresh, password recovery and delivered confirmation mail remain unverified.
