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


## First Vercel Production verification

December 11, 2026. The candidate reported a successful 21-second Production deployment, FastAPI automatic detection, root `./`, defaults for build and output, and 11 Production-only variables. The public HTTPS origin responded directly to probes.

| Probe | HTTP | Observed result |
| --- | --- | --- |
| GET `/health` | 200 | Application returned `{"status":"ok"}`. |
| GET `/ready` | 200 | Function completed its PostgreSQL `SELECT 1` on all three probes. |
| GET `/docs` | 200 | Returned Swagger UI HTML. |
| GET `/openapi.json` | 200 | Full JSON equality with `docs/openapi.json`, 40 paths on each side. |
| GET `/api/v1/me`, missing and expired access token | 401 | Both requests returned the authentication error. |
| POST collection provisioning, split execution and split preview without authentication | 401 | All were rejected before their handlers. |
| POST internal dispatch without authentication | 503 | Code returns 503 before credential comparison when dispatch configuration is missing or empty. |
| POST unsigned HePaid callback | 503 | Adapter unavailable before signature validation. Signed delivery and invalid-signature handling still need hosted credentials. |

A separate read-only connection using the restricted runtime credential reached PostgreSQL 17.12 through the Transaction Pooler and read revision `0005`. The login matched the expected runtime role, lacked superuser, create-database, create-role and bypass-RLS attributes, and lacked CREATE on public. Public readiness checks database access from the deployment. The separate SQL check establishes the privileges of the prepared credential.

Health samples took 345–955 ms and readiness took 600–1,993 ms. These client timings and cache headers do not measure function initialization or connection reuse. HTTP probes establish basic runtime compatibility. Exact deployed Python patch version, source revision, internal errors and initialization metrics require access to the Vercel deployment dashboard. The first request in the sandboxed terminal failed DNS resolution. The approved network execution reached the deployment and returned HTTPS responses.


To associate live traffic with the database role, a read-only observer measured normalized readiness statements in `pg_stat_statements`. The runtime login was denied access to the extensions schema. The migration login could read the counters without changing any grants or schema. An idle control increased no counter. One successful hosted request increased the restricted role count by one, and three more increased it by three. Counters for other roles stayed unchanged. The runtime DSN required TLS. At this checkpoint the hosted database had no wallet rows and no PaySplit profile yet for the approved Supabase subject.


### Vercel dashboard and concurrency follow-up

The candidate inspected the Hobby Production dashboard and reported Ready on `main` at `eddedf2`, matching local Git commit `eddedf21ca4033ba0cb9a6f903367e4378d4fb23`. The build selected Python 3.14 from `.python-version` on `x86_64-unknown-linux-gnu`, with Vercel CLI 68.9.0 and uv 0.13.9. It created the virtual environment, installed `requirements.txt`, and compiled bytecode. The candidate saw no build errors, a 10-second build, a 20-second dashboard deployment duration and a 24.47 MB build cache. The initial 21-second estimate came from the first report.

In the inspected 30-minute Production log window the candidate saw one Info event and zero warnings, errors or fatal events. The Info event showed an outbound Supabase Auth JWKS GET returning HTTP/1.1 200 during an identity request. This establishes hosted key retrieval. A currently valid customer JWT, owned-resource and administrator policies still require direct verification.

Four concurrent HTTPS readiness requests all returned 200 in 3,956–4,524 ms. Two subsequent-in-session batches using fresh clients returned 200 for health in 570–808 ms and readiness in 877–982 ms. The separate initial serial samples appear above. No pool failure surfaced in this small burst. Pool saturation, connection reuse and cold starts require platform metrics. No measured duration in this record is a confirmed cold start.

The focused local API, administrator, webhook, Prembly and email regression run reported 38 passed with one Starlette TestClient deprecation warning. The sandboxed TestClient invocation stalled. An approved execution of the same focused tests outside that environment completed. The regression uses controlled data and provider responses.


### Hosted Supabase session and Prembly sandbox evidence

The candidate refreshed the authorized sandbox user's Supabase session in the ignored local environment. The hosted API returned HTTP 200 for identity, dashboard, wallet list, balances and notifications with that genuine token. An altered signature returned 401. The customer received 403 for both administrator overview and a valid-shaped administrator salary-test request. An owned empty wallet returned 201 on creation, 200 on read and 204 on archive. A separate empty wallet seeded for a synthetic second PaySplit owner was live during the customer request and returned 404. That wallet was archived after the test. The synthetic owner remains as a test record and has no Supabase session.

| Hosted operation | HTTP | Observed result |
| --- | --- | --- |
| GET `/api/v1/kyc` before verification | 200 | Unverified and no tier. |
| POST `/api/v1/split-executions/preview` before verification | 403 | `kyc_required`. |
| POST `/api/v1/kyc?identity_kind=bvn` | 202 | Prembly sandbox reported verified. |
| GET `/api/v1/kyc` after verification | 200 | Verified at `sandbox_verified`. |
| POST `/api/v1/split-executions/preview` after verification | 503 | `kyc_tier_limit_unconfigured`. |
| POST `/api/v1/split-executions` with a nonexistent cycle | 404 | `cycle_not_found`. |
| POST `/api/v1/wallets/{id}/provider-account` | 503 | `provider_savings_unconfigured`. |
| POST `/api/v1/collection-account` with verified user | 503 | `provider_configuration_missing`. |

The restricted runtime SQL connection observed the committed Prembly check, one completed evidence job with distinct fields for BVN face-bound identity and liveness references, and one queued `kyc_verified` notification job. No notification delivery row existed yet. Before and after the probes the scoped user had zero collection accounts, executions, journals and transfer intents. The hosted collection, journal and transfer totals were also zero at the final read. No real money or identity data was used.

Prembly uses the vendor's synthetic BVN and public image fixture. The adapter performs two provider calls, one liveness and one combined BVN and face-match operation. The NIN option, authenticated administrator-only feature switch, actual email delivery, signed provider callbacks and scheduler recovery remain separate verification items.


## HePaid integration handoff and local root route

The official HePaid Markdown documentation linked to the Test Console, whose landing page returned HTTP 200. The test product read again accepted the privately configured secret. The provider's published simulator example expressly refers to test Wema wallets. Support for the specific dedicated virtual account, candidate access, fixture values, fee schedule, approved tier cap, callback and settlement remain unverified. The ordered [candidate checklist](HEPAID_FEASIBILITY.md#candidate-checklist-for-the-first-hosted-hepaid-settlement) specifies the evidence and handoffs.

At that checkpoint the local `GET /` returned HTML with PaySplit's name and relative links to documentation, health and readiness. A test exercises it with no database or Auth configuration and checks the response content type and OpenAPI representation. Regenerated OpenAPI contains 41 paths. Production was on the earlier revision during that checkpoint. The December 12 approved release later deployed this route.

Local pytest completed with 97 passed, six PostgreSQL-only tests skipped, and one Starlette TestClient deprecation warning. Docker Desktop's Linux engine was unavailable, so no disposable PostgreSQL suite ran in this pass. The separate existing restricted-runtime check passed against hosted Supabase, including exact grants, synthetic ledger and lease checks in a rolled-back transaction, no retained rehearsal rows and dispatcher authentication with an injected dry-run handler. The suite exercised expired-lease replacement and stale-worker fencing. No hosted scheduler dispatch was executed.

A live ZeptoMail probe returned 220 for STARTTLS and 235 for authentication with no message submitted. Supabase Auth settings returned 200 with email enabled. An invalid refresh request and a password recovery request without a recipient each returned 400 with `validation_failed`. A read-only query found one completed KYC evidence job and one queued notification, with no payment work in the queue. Genuine refresh and recovery delivery await the approved session and inbox.


### Verified Supabase refresh and email hold

Candidate privately supplied an authorized, unused refresh token and corresponding access token. Hosted identity returned 200 before the grant. Supabase refresh returned 200, both tokens changed, and the replacement access token returned 200 for the same PaySplit user. Supabase subject and session ID stayed the same and expiry advanced. Both replacements were saved atomically in the ignored `.env` with permissions 0600. Git tracking and Vercel exclusions were checked. No credentials or identity values were logged. No prior-token replay was performed.

The candidate has a separate deliverable inbox. The existing synthetic user's mailbox is undeliverable. Sender authorization and the recovery redirect allowlist are unconfirmed. No email was sent and the existing KYC notification remains held. There is no PaySplit API recovery callback. A proposed exact loopback callback and Supabase dashboard steps are documented in [provider setup](PROVIDER_SETUP.md#recovery-redirect-and-test-user-setup).

The focused HePaid adapter, flow, provisioning and webhook suite passed 12 tests, with one PostgreSQL-only provisioning race skipped and one known Starlette TestClient warning. Both recovery CLIs loaded and accepted the help flag. No operator recovery command changed hosted data and no provider write ran.


### Publication preflight on PostgreSQL 18

Reloaded both current private token entries and ran a single genuine refresh. Baseline and post-refresh hosted identity returned 200. Supabase returned 200, both tokens rotated, expiry advanced, and the same Supabase session and PaySplit user were observed. Replaced both values atomically in ignored local storage.

Docker was unavailable in the prior pass. This pass extracted Ubuntu PostgreSQL 18.7 packages and runtime libraries into a temporary directory. The initial SQL_ASCII cluster caused Psycopg to return bytes for the server version, which SQLAlchemy rejected. A fresh UTF-8 cluster on an owner-only Unix socket resolved this. The test database was disposable and had no TCP listener. `alembic upgrade head` and `alembic check` succeeded. The complete suite reported 103 passed, zero skips and one existing Starlette TestClient warning. All six PostgreSQL-only cases ran. The disposable server was stopped.

Hosted dispatch returned 503 with missing and intentionally invalid authorization. The deployed handler checks dispatch configuration before examining the bearer value. The probes did not start work. The GitHub workflow API returned 200, state active, and zero runs. The read-only hosted queue check found one completed KYC evidence row and one queued notification. The local recovery harness bound the proposed callback URL and passed a synthetic callback test without emailing anyone. Supabase redirect allowlisting, sender authorization and real recovery delivery remain separate pending checks. No publication commit or deployment was made.

### Payment provider fallback feasibility

The candidate reported lack of access to the HePaid organizer console. The Flutterwave v4 signup landing responded 200 and it is the leading independent sandbox candidate. Paystack balance returned 200. DVA listing, providers and an incomplete Test Bank creation validation probe returned the same explicit feature entitlement 403. Monnify documents reserved-account simulation and unsigned Sandbox notifications. The mocked Flutterwave preflight used the documented OAuth endpoint and two sandbox read routes. Candidate OAuth and all financial results remain unverified. [Comparison and next actions](PAYMENT_FALLBACK.md)


### Flutterwave candidate sandbox provisioning

The candidate observed that HePaid Test Console self-signup is closed. The organizer console remains unavailable and further HePaid investigation is paused. Candidate Flutterwave v4 credentials were detected privately. The sandbox OAuth exchange, customer list and NGN available balance read succeeded. Provisioned one synthetic customer and reusable NGN static account with the vendor’s test identity example, zero amount and stable idempotency keys. Authenticated account read-back matched the customer and merchant reference. Same-key replay returned the original account. The initial and final available balance matched and linked charges were zero. No salary funds or payout activity occurred. The Flutterwave adapter remains outside the running financial path while static simulation, signed delivery, wallet linkage and payout policy are pending. [Evidence and gates](PAYMENT_FALLBACK.md#observed-dedicated-account-proof)

The complete PostgreSQL 18.7 regression after the Flutterwave provisioning change passed 112 tests with zero skips. Alembic reported no schema drift. The existing Starlette TestClient deprecation warning remains.

### Published Flutterwave evidence-only receiver

Published `8458ed41496ad12993bfd5f78bf9d1c2ecab06da` to main with only the four approved receiver and test paths. No private notes or credentials were included. The staged Gitleaks and exact configured-value scans passed. Nineteen tests passed against the exact staged snapshot. The complete local PostgreSQL regression passed 113 tests with zero skips, one existing warning and no schema drift. GitHub CI and Vercel reported success. Hosted health and readiness returned 200. Anonymous and expired access tokens returned 401. The Flutterwave receiver returned 503 at its missing signing-secret gate.

The candidate-owned sandbox issued OAuth credentials, returned an NGN available balance and produced a creation-time static VA simulation. The requested 1,500 NGN yielded a 175 NGN charge, unsettled on follow-up, without an available-balance increase. The separate prior static account's charge pointed to a completed settlement record without a corresponding available-balance change. Independent sandbox transfers completed before the latest hold and returned verified FAILED, FAILED and SUCCESSFUL statuses with no available-balance change. No further financial writes were initiated. [Detailed incident and operator checklist](PAYMENT_FALLBACK.md#hosted-flutterwave-receiver-and-observed-sandbox-scenarios)

A subsequent hosted GET returned OpenAPI HTTP 200 and exact JSON equality with the approved commit's published contract. [GitHub CI run](https://github.com/nnamanimerit94/paysplit-backend/actions/runs/48860226050) completed successfully. The unsigned Flutterwave probe still returned 503, and no fresh Supabase token was available at this check.

### Flutterwave configured receiver verification

Candidate-reported manual work completed the random signing secret generation, Vercel Production configuration and redeploy, and the matching Flutterwave Test URL and Secret hash. Live unsigned and incorrect-signature requests each returned 401 instead of 503. Health, readiness, docs and OpenAPI returned 200, and the full hosted OpenAPI still matched the published receiver revision. Anonymous identity returned 401. Supabase refreshed the saved authorized session over HTTP 200 and rotated the credentials privately. Same-session hosted identity, dashboard and KYC returned 200, and customer admin access returned 403.

The documented v4 resend API returned 404 with `1601404` for three existing sandbox resources. The later charge and transfer responses explained that Flutterwave could not find a webhook endpoint. No genuine inbound event or duplicate was observed. The scoped database contained zero provider events, pay-ins, journals, executions and intents, and two existing jobs. Financial counts remained unchanged. No new sandbox transaction was initiated. Candidate confirmation of the matching Test application and approval for a possible creation-time simulation were requested. [Detailed evidence](PAYMENT_FALLBACK.md#hosted-signing-configuration-and-resend-verification)

The final read-only count repeated the zero evidence and financial counts after resend attempts. The scheduler remained at HTTP 503 before any job claim. The local recovery harness again bound the configured loopback address without sending email.

### Approved Flutterwave callback experiments and demo draft

The candidate confirmed that the configured Test URL and Client ID match, the Secret hash is masked, and the dashboard exposes no send or delivery controls. A single approved static creation returned 201 and read back active. The linked charge was succeeded for 175 NGN after the 1,500 NGN scenario input, unsettled with no settlement reference. A resend for that new charge was accepted with 201 but yielded no matching database event. One conditionally approved Test direct transfer with an explicit callback URL returned 201/NEW and read back 200/FAILED with code 0307 for insufficient balance. The provider echoed the exact callback URL. No genuine signed evidence arrived for either operation, including a later read. Available balance stayed at 533,230,881 kobo. No PaySplit financial record or new job appeared. [Exact procedure and evidence](PAYMENT_FALLBACK.md#one-approved-simulation-and-one-conditional-callback-probe)

A fresh hosted demo capture observed 200 for health, readiness, OpenAPI, identity and KYC, 403 for customer admin access and 401 for unsigned Flutterwave. The local captioned draft is 3 minutes 54 seconds, H.264, 1280×720. It uses sanitized evidence summaries and has no narration. It was not uploaded. The no-send recovery harness bound locally and the targeted mail and webhook regression passed 15 tests with one existing warning. Recovery and inbox delivery still require the configured redirect and authorized sender. Hosted scheduler still has no approved due queue to drain.

### Squad sandbox feasibility verification

Current documentation and the sandbox homepage returned 200. Signup returned 403 both with and without a trailing slash. An empty, unauthenticated simulator POST and a deliberately nonexistent control returned the same 401. OPTIONS returned 200 for both. Account list, webhook logs, merchant balance and payout re-query returned 401 without credentials. There is no local Squad sandbox key. The current docs still describe the existing-account simulator, signed virtual-account notifications, ledger balance and transfer read-back. GTBank settlement account, merchant profiling, approved synthetic fixtures and spendable payout linkage remain unresolved. No provider writes or adapter changes were made. [Exact probes and release gates](PAYMENT_FALLBACK.md#squad-endpoint-and-enrollment-verification)

### HePaid API-only reinvestigation

Read-only probes on the supplied key returned HTTP 200 from product, balance and bank-directory endpoints. Product mode was Test and key kind Secret. The NGN available balance was positive and outbound inTransit was zero. No pending-incoming or organization ledger amount was returned. The authorized PaySplit sandbox user had no HePaid collection account, provider-backed wallet, guard or payout intent. No product-wide customer records were read. The official 42-path product OpenAPI had no simulator, organization ledger, or webhook management route. No HePaid write, payment, payout or provider-side verification refresh was invoked. Local fixture-backed regression reported 13 passed, one PostgreSQL-only skip and one existing warning. [Reinvestigation evidence](HEPAID_FEASIBILITY.md#read-only-reinvestigation-after-the-api-only-lead)

The follow-up HePaid read-only run reproduced exact HTTP 200 responses from `GET /v1/product`, `GET /v1/balances` and `GET /v1/banks`. The Test available balance was unchanged and inTransit stayed zero. All authorized sandbox subjects combined had zero HePaid DVA bindings, provider-backed wallet bindings and transfer intents. The versioned public schema again returned 42 paths. The official webhook and transaction verification Markdown both returned 200. The review stayed within the existing read-only scope.

### One approved HePaid DVA creation

Candidate selected HePaid as the primary payment candidate again. Pinned Test product and opening balance returned 200. The existing guard committed and the authorized synthetic owner made one Wema DVA POST, which returned HTTP 422. The local response hook could not decode the unbuffered error body. An authenticated exact-reference GET returned 404 not_found, candidate account binding remained absent, and the guard remained in reconciliation. Aggregate available and in-transit funds and all candidate financial counts were unchanged. No retry, simulator deposit or payout was made. The official simulator example remains wallet-specific. An independent review prepared a polling design and regression plan without code changes. Local recovery bound loopback without email, and 22 focused HePaid, mail and webhook tests passed with one existing warning. [Attempt and operational next steps](HEPAID_FEASIBILITY.md#primary-integration-and-single-approved-dva-attempt)

### HePaid validation diagnostics and fixture investigation

Implemented buffered HePaid error diagnostics with strictly allowlisted response metadata and response correlation IDs. Tests reproduce the original unread-stream hook failure and verify collection after the body is buffered, including redaction of values and unexpected bodies. Independent specialists verified the current Test contract, audited the guard recovery proposal, and checked readiness for the demo, email and scheduler. The request was structurally complete, but the Nigerian identity requirement applies at the provider boundary. No accepted HePaid synthetic fixture or identity-free NGN alternative was established. The previous 422's provider code is unknown. No new provider operation or guard change was made. [Diagnostics, identity and correction template](HEPAID_FEASIBILITY.md#resolving-the-hepaid-creation-rejection)

PostgreSQL 18.7 passed all 116 tests with zero skips, one existing TestClient warning and no schema drift. The no-email loopback recovery bind passed. The 41-path local OpenAPI matched the current application and adds only the local root to the 40-path published contract. Gitleaks on publication candidates found no leaks. The exact-value check first flagged two published local database defaults copied into the local environment. After excluding only those exact template matches, no configured private value was found in candidate files. Restored the demo runbook that had been overwritten with reviewer content, retaining verified hosted fallback guidance. The 3:54 local captioned draft remains available. Actual mail requires sender and inbox approval, plus the recovery redirect allowlist. Hosted scheduler processing needs a controlled queue and dispatch configuration. Nothing was pushed or deployed.

### December 12 email evidence and parallel readiness

At 03:25 Africa/Lagos the candidate observed a genuine Supabase dashboard password recovery email in the new controlled Gmail test inbox. The candidate had configured the exact loopback redirect and created a separate confirmed test user. The displayed sender was PaySplit at the approved organization sender address with subject Reset your password. The dashboard operation used the Site URL fallback. No previous recovery link is reused. Local app configuration selects ZeptoMail and the From mailbox matches the candidate-observed sender. The fresh PKCE update and the separate app delivery await the approved inbox and test password in ignored local configuration.

The final candidate's disposable PostgreSQL 18.7 run reported 123 passed, no skips, one existing warning and no Alembic drift. The local loopback bind passed without sending. A new scheduler probe-only mode confines claims to inert scheduler probes. A regression leaves the old notification untouched, fails closed on invalid probe mode, and processes one overdue probe exactly once. Hosted config, rollout and observed missed-run recovery await approval. The candidate's manual configuration and timings are consolidated in the [publication checklist](deployment.md#final-publication-and-dashboard-checklist).

Final live read-only preflight returned 200 for health, readiness and OpenAPI. The unauthenticated dispatcher remained 503. The hosted queue contained the original HePaid guard in reconciliation, one completed KYC evidence job and one held queued notification. Ledger, execution and transfer-intent totals were zero. The exact-value and Gitleaks scans covered 71 publication candidate files and found no private values or leaks. Git staging remains empty.

## December 12 defensive audit

The isolated PostgreSQL baseline passed 123 cases. The final audit suite passed 126 without skips or failures, including the PostgreSQL-only cases. Alembic detected no drift. The new checks cover JWT rejection and failure-closed HePaid funding/savings decisions. [Security results](SECURITY_TEST_REPORT.md) · [Complete test inventory](TEST_INVENTORY.md) · [Threat model](THREAT_MODEL.md)

### Approved release deployment

Release `a05622ac0d87c00ef859f3a36241f55416721157` was approved and published to `main`. GitHub confirmed the CI run succeeded and Vercel reported successful deployment for the same SHA. HTTPS requests returned 200 for `/`, `/health`, `/ready`, `/docs` and `/openapi.json`. The root links were present, and the 41-path contract matched the published JSON exactly. Unauthenticated `/api/v1/me` returned 401. The separate PaySplit notification reached the candidate-controlled inbox. The second explicit-loopback recovery request returned 200, then the harness stopped before a verified exchange or password change. Hosted dispatch remains paused. [GitHub CI](https://github.com/nnamanimerit94/paysplit-backend/actions/runs/48923839072) · [Vercel deployment](https://vercel.com/pay-split/paysplit-backend/AjAUpgT9YQ98dYFnfC3hs6d4FY47)

### Recovery investigation and local follow-up

The candidate reported one Supabase verify login redirect (HTTP 303), followed by three token-not-found responses (HTTP 403). This points to consumption on the initial verification. Dashboard client attribution remains open. The intentionally disabled Supabase Data API explains the documented missing placeholder-schema condition; PaySplit readiness returned 200 through its own PostgreSQL connection. Re-running the full isolated PostgreSQL suite on the working tree passed 127 tests without skips, and Alembic detected no drift. The public OpenAPI still matches the deployed release. Hosted scheduling remains paused. [Provider investigation](PROVIDER_SETUP.md#recovery-verification-timeline) · [Deployment notes](deployment.md#supabase-data-api-disabled-and-readiness-signals)

### Genuine recovery completed

For the dedicated sandbox account, a separately authorized Admin API setup established a baseline that passed ordinary sign-in. A later Windows-only email recovery successfully exchanged the PKCE code, set the distinct policy-compliant password, signed in and reached hosted `/api/v1/me` with HTTP 200 at each step. Supabase returned HTTP 400 `invalid_credentials` for the old baseline. Neither the admin key nor privileged endpoints were used after establishing the baseline. [Provider setup evidence](PROVIDER_SETUP.md#verified-windows-only-pkce-recovery)

### Scheduler probe preparation

The candidate confirmed the GitHub scheduler opt-in was false. The restricted database role took a read-only baseline with no due or reclaimable probe jobs, one held notification job, and zero pay-ins, journals, executions or transfer intents. The baseline fingerprints non-probe jobs and tracked financial and notification tables for later no-change verification. No authenticated dispatch or database mutation has been performed at this checkpoint.

### Hosted isolated dispatcher verified

The candidate saved `DISPATCH_PROBE_ONLY=1` and sensitive `DISPATCH_TOKEN` in Vercel Production, then redeployed the existing `a05622ac` source. GitHub opt-in was independently read as false. The hosted endpoint returned HTTP 401 with missing and incorrect authorization. One dedicated queued probe returned HTTP 200 with one claim. The database showed the same job done with exactly one attempt, no error and both lease fields cleared. A second authorized call returned HTTP 200 with zero claims. Read-only snapshots found no changes to non-probe jobs, held mail, notifications, wallets, collection accounts, pay cycles, pay-ins, refunds, executions, transfer intents, journals or provider events. The held notification remained queued and no financial records were created. This verifies direct hosted dispatch. A GitHub `schedule` event and missed-wake-up recovery remain separately tracked.

The separate scheduled probe stayed queued with zero attempts past the disabled 06:47 WAT cron boundary. GitHub reported no workflow runs at the checkpoint. The scoped row fingerprints remained unchanged. The complete local PostgreSQL regression passed 128 tests with no failures or skips, and Alembic reported no drift. A redacted public-candidate Gitleaks scan found no leaks. No payment-provider operation was attempted.

The candidate temporarily opted in after the disabled boundary. GitHub listed the workflow as active on default branch `main`, but no natural `schedule` run was observed within the controlled window ending at 06:59 WAT. The opt-in was restored to false and read back. The scheduled-test probe still had zero attempts and no lease. Held mail and all tracked non-probe and financial fingerprints still matched. The workflow was never triggered manually. Scheduled authentication and missed-wake-up recovery remain unverified. Vercel remains in Production probe-only mode.

### Final local candidate

Reconciled the candidate's private PRD and Scope extracts with FR-18 and the existing mandatory requirements matrix. The local signed split confirmation now binds reviewed state under the execution transaction and preserves automatic behavior and exact idempotent replay. Restricted connection handling prevents an auth read from holding an extra checkout during a money operation. The real PostgreSQL suite passed 137 tests, including pool saturation and recovery. Alembic detected no drift. The dependency scan covered all 35 pinned entries without finding a known vulnerability. The published Vercel origin remains on the existing revision and matched its exported contract. GitHub scheduling remains false. The candidate was not published or deployed during this phase.

### Release ca6ed61 and hosted acceptance

The approved 26-file snapshot was staged and scanned before publishing `ca6ed6116bc4c6828b134ea95d34ecdf9ee77b4f` to `main`. GitHub CI and Vercel deployment succeeded. The hosted root, health, readiness, Swagger UI and OpenAPI endpoints returned 200. The 41-path OpenAPI matched the committed export exactly, including the preview response schema. The dedicated synthetic user's expired access token was replaced through one approved Supabase refresh request, HTTP 200. The rotated credentials were saved in the ignored private file with restricted permissions and the refreshed token returned 200 at hosted `/api/v1/me`. Missing authentication returned 401 and customer administrator access returned 403.

The hosted new manual execution without confirmation returned 422 `split_preview_required`. A read-only preview returned 503 `kyc_tier_limit_unconfigured`. The candidate reported configuring the sensitive Production signing secret. The deployed caller stops at the existing eligibility gate before signing a preview. The hosted check therefore verifies the contract and confirmation requirement. Positive funded previews, stale confirmation rejection and concurrent execution remain tested against isolated PostgreSQL. The scheduler variable remained false and unauthenticated dispatch returned 401. [GitHub CI](https://github.com/nnamanimerit94/paysplit-backend/actions/runs/48960073091) · [Vercel deployment](https://vercel.com/pay-split/paysplit-backend/83YeqjZDrE13rMWAt5TNpDd1XpjB)

The release smoke checks left the scheduled-test probe queued at zero attempts, with held mail and tracked provider and financial records unchanged. The subsequent unpublished request-body hardening passed 139 isolated PostgreSQL tests and the migration consistency check. It introduces a 64 KiB bound on API mutation body parsing while preserving independent webhook and dispatcher handling.

### Final submission candidate acceptance

The final acceptance pass rechecked the supplied Scope, PRD and previously reviewed role and Figma evidence. The requirements matrix classifies all 33 numbered requirements. Beneficiary detail now includes the creation time and linked non-archived split rule for the owner. The candidate's new 64 KiB API body cap was checked against an exact-limit multi-chunk body, an oversized streamed body, an oversized declared JSON body and the bodyless KYC start with a controlled Prembly fixture. The exact candidate passed 141 tests in isolated PostgreSQL, with zero failures and skips and one existing TestClient warning. Alembic found no drift. The dependency advisory scan found no known matches across 35 pinned entries. These changes are local and await approval.
