# Deploy the PaySplit sandbox API

This runbook describes the candidate-owned Vercel Hobby and Supabase setup. Confirm the deployment is authorized and the selected free plans cover the assessment before exposing it. Record the deployed URL, commit and checks only after observing them.

## Prepare the database

1. Use an isolated Supabase project for the assessment. Disable its Data API so clients reach financial tables through the ownership checks in FastAPI. Confirm Auth is enabled separately, with an asymmetric signing key and approved email settings and recovery redirects. See the [provider setup guide](PROVIDER_SETUP.md).
2. Use the dashboard connection parameters for that project. Use a direct IPv6 connection or IPv4 session pooler for the migration role, and the transaction pooler for the application role. Require TLS and keep the database password URL-encoded in the connection string. The application disables driver-side prepared statement caching for transaction pooling.
3. Set `DATABASE_URL` in a private shell to the **migration** connection URL and run `python -m alembic upgrade head` followed by `python -m alembic current`. Verify the revision matches `python -m alembic heads`. The runtime role needs only the application table permissions it uses, including journal inserts and reads. Keep schema ownership and DDL privileges with the migration role.
4. In Vercel, set `DATABASE_URL` to the **application** connection URL. Never paste a database URL into repository content or show it in logs. `/ready` checks a database query. The migration revision check above confirms the schema was applied. [Supabase database connections](https://supabase.com/docs/guides/database/connecting-to-postgres)

## Configure the Vercel project

1. In the candidate's Vercel Hobby dashboard, select **Add New → Project** and choose GitHub. When prompted to install or configure the Vercel GitHub App, select the candidate's GitHub account and grant access only to `paysplit-backend`. Return to Vercel, choose that GitHub namespace, and import the repository. Confirm `main` is the Production branch. The candidate reported a repository-scoped installation and import. [Vercel GitHub integration](https://vercel.com/docs/git/vercel-for-github)
2. Keep the root directory at `./`, confirm the FastAPI preset was detected, and leave build, install, output and development overrides disabled. Vercel discovers the ASGI app in `app/main.py`, uses `requirements.txt`, and the repository requests Python 3.14 in `.python-version`. [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi)
3. Add the checklist variables individually in the import screen or **Settings → Environment Variables**, with **Production** selected. Production is the stable deployment target for the assessment sandbox. Apply settings to a new Production deployment when changed. Keep the database DSN, test key and restricted fixture values in private configuration. Use sensitive variables for credentials when available and keep screenshots, terminal output and Git free of values. The migration DSN, Supabase service-role key and test user's access token stay outside Vercel. The Supabase publishable key belongs in clients that call Auth directly. Configure browser CORS and administrator subjects separately when needed. [Vercel environment variables](https://vercel.com/docs/environment-variables)
4. Select **Deploy**, then open the Production deployment and check its status, source revision, build log and Domains entry. The candidate reported 11 Production-only settings and a successful 21-second first deployment. The list below reconstructs the 11 names from the initial checklist. Dashboard values were kept private. The candidate later confirmed `main` and source revision `eddedf2` in the Production dashboard.

| Initial Vercel checklist variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Restricted app login over TLS via the Supabase Transaction Pooler. |
| `SUPABASE_URL` | Trusted Auth project origin used to derive the JWT issuer and public key URL. |
| `SUPABASE_AUDIENCE` | Expected JWT audience for signed-in users. |
| `KYC_PROVIDER` | Selects the Prembly sandbox flow. |
| `PREMBLY_SECRET_KEY` | Authenticates sandbox identity requests. |
| `PREMBLY_TEST_AUTH_SUBJECTS` | Limits the fixture flow to approved Supabase subjects. |
| `PREMBLY_TEST_BVN` | Identifies the approved synthetic BVN fixture. |
| `PAYMENT_PROVIDER` | Selects the HePaid payment adapter for provisioning. |
| `HEPAID_PROVIDER_SAVINGS` | Keeps provider-backed savings disabled for the internal-goal design. |
| `HEPAID_ENABLE_TEST_IDENTITY_FIXTURE` | Keeps optional provider identity fixture submission disabled until approved. |
| `ADMIN_TEST_PAYIN_ENABLED` | Keeps the admin salary-test entry point disabled until sandbox prerequisites are met. |

After deployment, set `PAY_SPLIT_URL` to the actual HTTPS origin without a trailing slash and run:

```bash
curl --fail --silent --show-error "$PAY_SPLIT_URL/health"
curl --fail --silent --show-error "$PAY_SPLIT_URL/ready"
curl --fail --silent --show-error --output /dev/null --write-out '%{http_code}\n' "$PAY_SPLIT_URL/docs"
curl --fail --silent --show-error "$PAY_SPLIT_URL/openapi.json" |
  python -c 'import json, sys; from pathlib import Path; assert json.load(sys.stdin) == json.loads(Path("docs/openapi.json").read_text()), "Hosted contract differs"; print("Hosted OpenAPI matches the published export")'
```

Set the HePaid test callback to the deployed `/api/v1/webhooks/hepaid` endpoint and configure its separate signing secret as `HEPAID_WEBHOOK_SECRET`. The Paystack and Dojah endpoints apply only if those providers are selected. Send approved test events and compare provider delivery with the persisted inbox, job and financial state. A signed ping is separate evidence from a credit linked to a settled transfer. Test callback latency after idle as well as when warm. [Vercel FastAPI](https://vercel.com/docs/frameworks/backend/fastapi) · [Python runtime](https://vercel.com/docs/functions/runtimes/python) · [Paystack webhooks](https://paystack.com/docs/v2/developer-tools/integration/webhooks)

## Activate the external scheduler

The optional [GitHub Actions workflow](../.github/workflows/dispatch.yml) sends one authenticated POST to the deployed API per run. It is disabled unless the repository variable `PAYSPLIT_SCHEDULER_ENABLED` equals `true`. Activate it only after the target URL and test provider configuration are verified.

Use the [probe-only operator checklist](#probe-only-operator-checklist) before authenticating any hosted dispatch request. The current dispatcher claims at most one job. Its HTTP response gives the claim count. The database record establishes job completion. The scheduler test verifies an inert job and unchanged held work. Payment settlement has separate evidence requirements.

The configured cron runs every five minutes beginning at minute two of the hour. GitHub can delay or drop scheduled runs and can disable inactive public schedules after 60 days. Vercel Hobby cron has different frequency limits. [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) · [Vercel cron limits](https://vercel.com/docs/schedules/cron-jobs/usage-and-pricing)

## Diagnose failures

| Observation | Check |
| --- | --- |
| Build fails before startup | Python and dependency versions, FastAPI detection and root directory. |
| `/health` succeeds and `/ready` returns 503 | Runtime database URL, encoded credential, pooler host and port, TLS and role access. |
| `/ready` succeeds and an owned route fails with missing tables | Verify the Alembic revision under the migration role of the same Supabase project. |
| Provider receives 401 | Compare test signing mode, configured secret and provider webhook URL. |
| GitHub sees 401 or a redirect | Compare the scoped scheduler secret, exact HTTPS origin and deployment protection. |
| A job stays pending | Verify provider confirmation, due timestamp, lease, retry state and the latest safe error code before taking action. |

Record sanitized timestamps, revision, health responses and callback/transfer references in the verification evidence. Hosted CI, Vercel, scheduler and real provider outcomes require separate observed evidence.

## Operator recovery of a submitted transfer

When a transfer remains ambiguous after its worker retries, first inspect the stored reference and provider status through the selected payment provider's test dashboard. On an authorized operator host with the selected sandbox database configured, enqueue an auditable verify-only job:

```bash
python -m app.reconcile "$TRANSFER_REFERENCE"
```

The command accepts a previously submitted transfer with a bound recipient and unresolved status. The dispatcher verifies the same reference and settles only from matching provider evidence. Repeating the command while a recovery job is outstanding reuses that job. If the provider has no record or the fee cannot be verified, investigate and keep the reservation. Processed inbound refunds are handled separately. Pending provider debits, chargebacks, and automatic account unfreezing require further reconciliation support.

### Recover a failed provider event

Find the inbox UUID for the signature-verified event and review its original job error. From the operator environment, run:

```bash
python -m app.reconcile --event "$EVENT_ID"
```

An exhausted event can be rechecked against provider evidence. The original inbox record is preserved. The replay operation makes no provider create or payout request and will not enqueue again while a replay is outstanding or after a successful replay. Inspect the new job's result and the ledger for the final outcome. If a refund exposes committed or otherwise uncovered funds, the account remains frozen and requires investigation.

### Recover an ambiguous virtual account response

A pending provisioning record blocks further creation requests. If its stored customer code is known and Paystack confirms an existing test dedicated account, use:

```bash
python -m app.recover_collection "$USER_ID" "$PROVIDER_VIRTUAL_ACCOUNT_ID"
```

The command fetches the provider account using GET, checks the test bank, NGN, assigned/active state and stored customer binding, then attaches it to the local user. An ambiguous customer create without a stored customer code requires provider confirmation and an operator investigation before any further submission. Do not delete the guard to retry an operation whose outcome is unknown.

## Verified migration checkpoint

Both candidate Supabase poolers authenticated and verified PostgreSQL 17.12. Alembic upgraded the intended database from an empty PaySplit schema to revision `0004` through the Session Pooler. Both poolers exposed all expected tables and revision `0004`. The verified credentials are still privileged migration credentials. Provision and check the scoped application role before configuring Vercel. ZeptoMail application relay authentication succeeded over TLS. Sender acceptance and actual inbox delivery still need an approved test.

For HePaid account recovery, omit the Paystack account ID and run `python -m app.recover_collection "$USER_ID"`. PaySplit reads the stable reference already in the provisioning guard and verifies the existing test account. If HePaid has no active account for that reference, leave the guard in reconciliation.

### Public schema access gate

Disabling the generated Data API and revoking unneeded database grants are separate controls. The hosted project initially granted `anon` and `authenticated` read access to all 17 PaySplit tables by default. Migration `0005` revokes all table privileges for those API roles, `service_role`, and `PUBLIC` on PaySplit tables only. Auth uses its own schema and is unaffected. Do not restore these broad grants on downgrade. Verify the candidate application role independently before public deployment. Do not configure the PostgreSQL owner's URL as the deployed application's runtime credential.

### Scoped runtime login

Provision a dedicated PostgreSQL login such as `paysplit_runtime` with a fresh password through the authorized database administration path. Give it `CONNECT` to the dedicated assessment database, `USAGE` on the application schema, and only the application table privileges it needs. Grant `SELECT` and `INSERT` on append-only journals, refund records, inbox records, transfer transitions and idempotency records. Grant `SELECT`, `INSERT` and `UPDATE` only on mutable application records (users, wallets, beneficiaries, rules, KYC, jobs, accounts, cycles, executions, transfers and notifications). Grant `SELECT` on pay-ins and the schema revision, plus `INSERT` and the specific `UPDATE` columns needed for pay-in attribution. Avoid `DELETE`, `TRUNCATE`, DDL, superuser, role management, and unrelated Supabase schemas. Test permissions with the runtime connection and keep Alembic on the separate migration connection. The runtime role's pooler username uses its own role name followed by the project suffix.

## Remaining candidate actions

1. **Confirm the Production source revision.** The candidate imported the authorized GitHub repository and deployed it. Compare the Production deployment's source revision in the dashboard with the approved repository revision. Check the build's detected Python version and preserve sanitized log evidence. Repeat the secret scan before any later publication.
2. **Set server environment variables in the intended sandbox deployment.** Copy only `DATABASE_URL` and `DISPATCH_TOKEN` from ignored `.env.runtime`. Set `SUPABASE_URL`, `SUPABASE_AUDIENCE`, `CORS_ORIGINS` for browser clients, and `ADMIN_AUTH_SUBJECTS` for designated admins. Keep owner URLs in `.env.remote`. Keep the Supabase publishable key in the client configuration for Auth. Never use a service role key as a user token.
3. **Enable HePaid when fixtures are confirmed.** Use `PAYMENT_PROVIDER=hepaid`, `HEPAID_SECRET_KEY`, `HEPAID_FIXTURE_EMAIL_DOMAIN`, and confirmed `VERIFIED_CYCLE_LIMIT_KOBO` and `TRANSFER_FEE_RESERVE_KOBO`. Leave `HEPAID_ENABLE_TEST_IDENTITY_FIXTURE=0` until the organizer confirms a synthetic identity. If required, enable it and provide `HEPAID_TEST_IDENTITY_TYPE` and `HEPAID_TEST_IDENTITY_NUMBER` privately. Leave `HEPAID_PROVIDER_SAVINGS=0` for the PRD's internal goals. Ask the organizer for the approved recipient bank/account, authorized simulator, and fee/cap assumptions.
4. **Wire signed callbacks after HTTPS smoke checks.** Register the Vercel origin plus `/api/v1/webhooks/hepaid` in HePaid Test mode. Save the one-time endpoint secret privately as `HEPAID_WEBHOOK_SECRET` and apply the environment change before selecting Send test. Verify callback delivery, then provision a dedicated Wema test account, simulate a deposit, verify a linked beneficiary payout and check the internal savings journal. Enable `ADMIN_TEST_PAYIN_ENABLED=1` only if the authorized admin is using the sandbox test path.
5. **Enable the approved KYC and email options.** Select `KYC_PROVIDER=prembly` and configure the proven candidate-owned `PREMBLY_SECRET_KEY`, approved `PREMBLY_TEST_BVN` or `PREMBLY_TEST_NIN`, and `PREMBLY_TEST_AUTH_SUBJECTS`. Dojah remains an alternative after sandbox access and verification. Confirm the ZeptoMail From mailbox and allowed test recipients, then copy the existing `ZEPTOMAIL_*` settings and `NOTIFICATION_EMAIL_BACKEND=zeptomail` to Vercel. Exercise actual Auth and application emails separately.
6. **Activate the scheduler last.** In the authorized GitHub repository, add the same `DISPATCH_TOKEN` as an Actions secret. Set `PAY_SPLIT_URL` to the deployed origin. Keep `PAYSPLIT_SCHEDULER_ENABLED` disabled until the live sandbox, callback and operator tests are ready. Then verify one scheduled settlement and recover after an intentional missed tick.

7. **Prepare the submission.** Provide the final public GitHub URL and use [reviewer notes](REVIEWER_NOTES.md) to describe the observed deployment and remaining limits. Include an optional supplementary file only if it adds sanitized evidence within the 20 MB limit.


## First Production deployment evidence

The deployed origin is [paysplit-backend-three.vercel.app](https://paysplit-backend-three.vercel.app). HTTPS probes on December 11, 2026 returned 200 for `/health`, `/ready`, `/docs` and `/openapi.json`. Swagger UI returned HTML. At that deployment the parsed JSON matched the published export with 40 paths and no differing sections. The December 12 release `a05622ac` added the root endpoint as a 41st path. The hosted export exactly matched that release. `/ready` runs `SELECT 1` from the deployed function. A separate read-only connection using the scoped runtime credential confirmed PostgreSQL 17.12, revision 0005, no elevated role attributes checked and no public schema CREATE privilege. A read-only database counter check correlated four more live readiness requests with exactly four statements under the restricted role, with no matching statements recorded under other roles. Captured latency was 345–955 ms for health and 600–1,993 ms for readiness. External timing includes network, routing, function and database time. Vercel's cache MISS header measures cache behavior and cannot establish a cold start. Four concurrent readiness probes returned 200 in 3,956–4,524 ms. A pair of fresh-client health probes returned in 570–808 ms, and readiness in 877–982 ms. No pool failure surfaced in the small sample. Connection reuse under cross-instance load and confirmed cold starts remain unmeasured. The candidate reported Ready on the Hobby plan at `main` commit `eddedf21ca4033ba0cb9a6f903367e4378d4fb23`. Build logs showed Python 3.14, Vercel CLI 68.9.0, uv 0.13.9, x86-64 Linux, dependency installation and bytecode compilation. The build took 10 seconds and the dashboard showed a 20-second deployment. Its 24.47 MB build cache and both elapsed times are build and deployment measurements. The inspected 30-minute runtime log window contained one Info entry showing HTTP 200 from Supabase JWKS and zero warnings, errors or fatal events. Exact runtime Python patch version and initialization metrics were unavailable. In the Vercel project, open **Deployments → Production deployment** to inspect the source revision and build log, then open **Logs** and filter to the target deployment and recent request window. Match route, response code and request ID. Use function initialization metrics where available to distinguish cold starts from slow network or database access. [Vercel runtime logs](https://vercel.com/docs/functions/logs)

### Prepare the remaining integrations

- **HePaid.** Confirm the authorized synthetic DVA and beneficiary fixtures, simulator access, fee reserve and tier limit. In Test mode register the stable HTTPS callback ending in `/api/v1/webhooks/hepaid`. Store the test API key and separate webhook signing secret as `HEPAID_SECRET_KEY` and `HEPAID_WEBHOOK_SECRET` and apply a Production deployment once approved. Start with the provider's signed test ping and record the callback status. The route acknowledges a valid ping without creating an inbox row. Verify durable inbox and job persistence when the approved simulator produces a supported credit event. Continue to reconciliation only after provider read-back confirms the eligible balance.
- **ZeptoMail.** Confirm the approved sender and sandbox test inbox. Supabase Auth and PaySplit send through separate relay configurations. Set the app transport and sender from the existing ZeptoMail checklist only when approved. Verify actual inbox receipt and match the application SMTP correlation ID to the queued event. The ID records submission acceptance. The approved inbox supplies delivery evidence. Keep existing queued work held until the mail path is ready.
- **Scheduler.** Keep the GitHub workflow opt-in disabled until work can safely drain. The hosted dispatcher currently responds 503 before comparing a bearer token, which is consistent with a missing or empty `DISPATCH_TOKEN`. When ready, configure that token in Vercel Production and as a GitHub Actions secret, set the origin variable, and redeploy. Verify missing and incorrect credentials return 401 before an approved dispatch. Use the workflow and recovery steps above to establish scheduled processing and missed-tick recovery.


### Protected endpoint verification

With a refreshed genuine Supabase token from the authorized sandbox user, identity, dashboard and balance endpoints returned 200. The hosted API returned 401 for an altered signature, 404 for an active foreign wallet and 403 for customer calls to the administrator overview and salary-test creation endpoints. The team used empty sandbox wallets and archived them after the checks.

Hosted Prembly BVN and face match plus liveness returned 202. A subsequent status request returned 200 and `sandbox_verified`. Read-only SQL confirmed both provider references and one queued verification notification. Preview returned 403 before KYC and 503 after KYC because the tier limit was unconfigured. Collection and provider-backed savings returned 503. Manual execution with a nonexistent cycle returned 404. None of the probes created financial records. [Observed HTTP results](progress.md#hosted-supabase-session-and-prembly-sandbox-evidence)


## HePaid readiness and approved release order

Start at the [official HePaid Test Console](https://hepaid-console-dev-14573850302.europe-west1.run.app). The [candidate checklist](HEPAID_FEASIBILITY.md#candidate-checklist-for-the-first-hosted-hepaid-settlement) provides the precise console, DVA, fixture, callback, funding, policy, automatic processing, reconciliation and administrator sequence. The existing deployed revision can accept a future signed ping once the provider settings are applied. Publishing the separate root endpoint requires approval for a later revision.

Before enabling scheduled dispatch, verify due jobs and process the approved KYC email separately from payment work. Rehearse the workflow with the opt-in disabled for a tick, then restore it for an approved due job. Compare the same job and execution identities before and after the next tick. The rollback-only runtime rehearsal and local stale-lease test are existing proof of database behavior. A real GitHub Actions tick and hosted financial settlement are separate acceptance evidence.

Latest scheduler preflight returned HTTP 503 for missing and invalid authorization. GitHub reports the workflow is active with zero runs. The queue still contains the undeliverable KYC notification. The next positive hosted check requires a configured dispatch token and a controlled, approved queue. [Preflight evidence](progress.md#publication-preflight-on-postgresql-18)

## Flutterwave Test evidence receiver

The approved receiver-only revision is `8458ed4`. Set `FLUTTERWAVE_SANDBOX_WEBHOOK_SECRET` as a sensitive Production variable in Vercel, redeploy, and use the same value as Flutterwave's Test Secret hash for `https://paysplit-backend-three.vercel.app/api/v1/webhooks/flutterwave`. Use the [operator checklist](PAYMENT_FALLBACK.md#configure-signed-test-delivery) to verify the unsigned rejection and signed durable receipt. OAuth credentials stay in the local sandbox environment for provider read-back. The receiver never enqueues financial work.

The candidate reported completing the matching Vercel and Flutterwave Test configuration. Hosted negative probes now return 401. Flutterwave v4 Test resend returned 404 with code `1601404`. Check the Test application and deployment registration before attempting any new provider scenario. [Hosted evidence](PAYMENT_FALLBACK.md#hosted-signing-configuration-and-resend-verification)

## Final publication and dashboard checklist

Use the ordered list for the December 12, 2026 submission. The deadline is 13:19 Africa/Lagos.

1. **Supabase recovery.** The candidate already confirmed the exact loopback redirect, separate deliverable Auth user and receipt of the dashboard recovery email. The private harness inputs are configured. Open only the newest approved recovery email while the listener is active. The configured Site URL remains a fallback for dashboard-generated mail. [Recovery setup](PROVIDER_SETUP.md#candidate-observed-recovery-email-delivery)
2. **Transactional email.** ZeptoMail accepted one PaySplit notification from an isolated local outbox, and the candidate confirmed inbox receipt. Keep the old undeliverable KYC job held. Hosted mail processing awaits a separately approved queue. [Delivery procedure](PROVIDER_SETUP.md#session-refresh-recovery-and-first-hosted-email)
3. **Published release.** The approved `a05622ac` is deployed, CI passed, and the public endpoints and OpenAPI were verified. The released API returned 401 without credentials. Fresh authenticated acceptance later returned HTTP 200 using the replacement sign-in session from the verified PKCE run. Keep private notes, dotenv files, private source requirements, demo working files and credentials outside publication.
4. **Hosted scheduler rehearsal.** For the approved revision, set Vercel Production `DISPATCH_TOKEN` and `DISPATCH_PROBE_ONLY=1`; redeploy so both are active together. In GitHub Actions settings add the matching `DISPATCH_TOKEN` secret and set `PAY_SPLIT_URL=https://paysplit-backend-three.vercel.app`. Keep `PAYSPLIT_SCHEDULER_ENABLED` false at this point. With approved database access create only a due `scheduler_probe` job with a unique reference and empty payload. Observe it remain queued while one wake-up is missed. Set `PAYSPLIT_SCHEDULER_ENABLED=true` for the controlled window, then observe a workflow run finish that same job exactly once. Check the held notification and financial counts before and after, then disable opt-in. The isolated probe mode fails closed on invalid values and never claims mail or financial jobs. The rehearsal proves queue recovery only. A future funded settlement remains separate.
5. **Payment options.** Keep HePaid primary and the original reconciliation guard in place. Request a confirmed synthetic HePaid Wema fixture and reference-reuse guidance. Retain Flutterwave's existing evidence-only receiver. Keep provider writes, simulator funding and payouts pending separate approval. [HePaid gate](HEPAID_FEASIBILITY.md#resolving-the-hepaid-creation-rejection)
6. **Study, demonstration and submission.** Reserve 10:30–11:30 WAT for technical review, 11:30–12:15 for recording and checking the 3–5 minute demo, and aim to upload by 12:30. This leaves 49 minutes before 13:19 for link checks and upload recovery. The captioned draft supports rehearsal. Show actual hosted results, clearly labeled fixture tests, and the unresolved provider and scheduler gates. [Demo runbook](demo.md)

### Probe-only operator checklist

- Prepare Vercel **Settings → Environment Variables** entries for Production, `DISPATCH_PROBE_ONLY=1` and a new URL-safe `DISPATCH_TOKEN` with at least 32 characters. Use the same token in GitHub **Settings → Secrets and variables → Actions → Secrets**. Keep the token out of shell history and logs. Under Actions **Variables**, use `PAY_SPLIT_URL=https://paysplit-backend-three.vercel.app` and keep `PAYSPLIT_SCHEDULER_ENABLED=false`. Applying Production environment settings and redeploying require separate authorization.
- Capture the held notification job's status and attempt count, plus financial and mail counts before any probe. Check the target release and expected probe-only configuration. After authorization and deployment, send one missing-token and one incorrect-token request. Both should return 401. A 503 indicates the configuration or database still requires investigation.
- After explicit authorization, create one unique due job through the approved operator path with kind `scheduler_probe` and empty payload. With scheduling still disabled, record that it remains queued past the intended tick. An authorized direct call can prove the hosted handler while keeping GitHub disabled. It should report `claimed: 1`; a repeat against the same queue should report `claimed: 0`. Verify that the probe is done with one attempt and that the held job and financial and mail counts are unchanged.
- To establish an actual scheduled wake-up later, obtain separate opt-in approval after the hosted probe passes. Create a separate inert probe, observe the scheduled workflow claim it exactly once, compare the same invariants and disable scheduling again. The direct call and local regression are limited to their respective execution environments.

### Supabase Data API disabled and readiness signals

The candidate observed repeated `pg_pgrst_no_exposed_schemas` errors together with a Supabase `/rest-admin/v1/ready` HTTP 503. Supabase documents that switching off its Data API can leave PostgREST running against this placeholder schema. The missing schema can keep PostgREST's schema cache unready and add PostgreSQL log entries. This observation is consistent with the project's intentional Data API setting. Keep the Data API disabled and the restricted runtime grants in place. No schema, role or gateway setting was changed during this investigation. [Supabase troubleshooting note](https://supabase.com/kb/troubleshooting/schema-pg_pgrst_no_exposed_schemas-does-not-exist) · [PostgREST schema-cache guidance](https://supabase.com/kb/troubleshooting/postgrest-error-pgrst002-could-not-query-the-database-for-the-schema-cache-c396e9)

PaySplit connects over PostgreSQL with SQLAlchemy and Psycopg. Its deployed `/ready` returned 200 and checks `SELECT 1` on the configured application connection. The root, health and OpenAPI endpoints also returned 200 and the hosted contract matched the export. Use PaySplit readiness and the restricted application runtime role's database telemetry to assess this connection. Supabase Auth and the PostgREST gateway have separate readiness and log sources. Investigate a changed Data API setting, a failing PaySplit readiness check, or errors tied to the application role separately.

### Observed scheduler result

For the `a05622ac` Production redeployment, Vercel remains in probe-only mode and GitHub's opt-in was restored and verified false. Direct hosted authentication and isolated dispatch passed. The first inert probe completed once and a repeat claimed zero, with the held notification and tracked financial records unchanged. A different due probe stayed queued with zero attempts during the scheduled verification window, which closed at 06:59 WAT without a GitHub workflow run. The origin and secret are configured. A later approved cron window can reuse that queued probe. [Chronology and test evidence](progress.md#hosted-isolated-dispatcher-verified)

### Candidate manual split signing and pool limits

The unpublished candidate requires a dedicated `SPLIT_PREVIEW_SECRET` of at least 32 characters. Generate high-entropy material locally, store it as a Production-only sensitive Vercel variable when the release is approved, and use the same value across its instances. Keep it separate from the dispatcher and provider secrets. Rotation invalidates unexecuted previews. Stored successful idempotent replays still work. Keep the hosted scheduler opt-in false and Vercel probe-only during this release.

The candidate's Psycopg engine allows four connections per application process, no overflow and a three-second checkout timeout. SQLAlchemy still disables Psycopg's connection-local statement preparation for transaction pooling. Pool acquisition failures return a generic 503. This bounds a single process. The platform can create multiple instances, so the Supabase pooler and quota still determine the aggregate budget. Hosted exhaustion has not been exercised.
