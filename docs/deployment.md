# Deploy the PaySplit sandbox API

This runbook describes the candidate-owned Vercel Hobby and Supabase setup. Confirm the deployment is authorized and the selected free plans cover the assessment before exposing it. Record the deployed URL, commit and checks only after observing them.

## Prepare the database

1. Use an isolated Supabase project for the assessment. Disable its Data API so clients reach financial tables through the ownership checks in FastAPI. Confirm Auth is enabled separately, with an asymmetric signing key and approved email settings and recovery redirects. See the [provider setup guide](PROVIDER_SETUP.md).
2. Use the dashboard connection parameters for that project. Use a direct IPv6 connection or IPv4 session pooler for the migration role, and the transaction pooler for the application role. Require TLS and keep the database password URL-encoded in the connection string. The application disables driver-side prepared statement caching for transaction pooling.
3. Set `DATABASE_URL` in a private shell to the **migration** connection URL and run `python -m alembic upgrade head` followed by `python -m alembic current`. Verify the revision matches `python -m alembic heads`. The runtime role needs only the application table permissions it uses, including journal inserts and reads. Keep schema ownership and DDL privileges with the migration role.
4. In Vercel, set `DATABASE_URL` to the **application** connection URL. Never paste a database URL into repository content or show it in logs. `/ready` checks a database query. The migration revision check above confirms the schema was applied. [Supabase database connections](https://supabase.com/docs/guides/database/connecting-to-postgres)

## Configure the Vercel project

Connect the authorized repository revision with the project root at the repository root, and select FastAPI if prompted. Vercel detects `app/main.py`, installs from `requirements.txt`, and selects Python 3.14 from `.python-version`. Use the Production environment for the assessment deployment even though the connected payment, identity and email accounts are test-only. Isolate previews from the deployed database and provider credentials.

Set server-side environment values using [the variable template](../.env.example) and [provider setup](PROVIDER_SETUP.md). In particular, restrict `CORS_ORIGINS` to actual browser clients, use the HePaid and Prembly test keys and approved fixture values, and keep `DISPATCH_TOKEN` separate from all provider keys. Disable deployment protection on the authorized public sandbox URL if it intercepts provider callbacks and assessor access.

After deployment, set `PAY_SPLIT_URL` to the actual HTTPS origin without a trailing slash and run:

```bash
curl --fail --silent --show-error "$PAY_SPLIT_URL/health"
curl --fail --silent --show-error "$PAY_SPLIT_URL/ready"
curl --fail --silent --show-error "$PAY_SPLIT_URL/openapi.json" |
  python -c 'import json, sys; spec = json.load(sys.stdin); required = {"/health", "/ready", "/api/v1/me", "/api/v1/kyc", "/api/v1/collection-account", "/api/v1/split-executions", "/api/v1/webhooks/{provider_name}"}; missing = required - spec["paths"].keys(); sys.exit(f"Missing paths: {sorted(missing)}" if missing else 0)'
```

Set the HePaid test callback to the deployed `/api/v1/webhooks/hepaid` endpoint and configure its separate signing secret as `HEPAID_WEBHOOK_SECRET`. The Paystack and Dojah endpoints apply only if those providers are selected. Send approved test events and compare provider delivery with the persisted inbox, job and financial state. A signed ping is separate evidence from a credit linked to a settled transfer. Test callback latency after idle as well as when warm. [Vercel FastAPI](https://vercel.com/docs/frameworks/backend/fastapi) · [Python runtime](https://vercel.com/docs/functions/runtimes/python) · [Paystack webhooks](https://paystack.com/docs/v2/developer-tools/integration/webhooks)

## Activate the external scheduler

The optional [GitHub Actions workflow](../.github/workflows/dispatch.yml) sends one authenticated POST to the deployed API per run. It is disabled unless the repository variable `PAYSPLIT_SCHEDULER_ENABLED` equals `true`. Activate it only after the target URL and test provider configuration are verified.

1. Use the generated `DISPATCH_TOKEN` from the private runtime environment. Set the same value in Vercel and the GitHub Actions repository secret. Store the HTTPS origin in the GitHub Actions repository variable `PAY_SPLIT_URL`. Keep secret values out of terminal recordings and workflow logs.
2. With the workflow on the default branch, set `PAYSPLIT_SCHEDULER_ENABLED` to `true`. Use its manual run once to verify authorization. The default cadence is every five minutes, beginning at minute two of the hour. The request requires HTTPS, does not follow redirects and times out after 45 seconds.
3. Check that a later scheduled run processes actual due work without manual dispatch. Simulate a missed tick in the sandbox by disabling the opt-in variable temporarily while a job is queued, then enabling it and observing the next scheduled run. Verify one settlement, unchanged duplicate counts and retained ledger history after a restart or redeploy.
4. Disable the opt-in variable when the test window closes. Confirm private repository compute allowance before leaving the workflow enabled. GitHub can delay or drop scheduled runs and disables inactive public schedules after 60 days. Standard public runners are free when an authorized repository can be public. Vercel Hobby native cron only runs each configured job once daily with hour-level precision. [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) · [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage) · [Vercel cron limits](https://vercel.com/docs/schedules/cron-jobs/usage-and-pricing)

The current dispatch call claims at most one job. Monitor due backlog and actual retry latency against the assessment. PostgreSQL retains work through missed ticks. A successful HTTP status shows that the dispatcher responded. Confirm provider references and ledger state to establish the financial result.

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

1. **Identify the candidate-owned GitHub repository and Vercel project.** Scan the exact staged files and reachable Git history before authorized publication. Connect the reviewed PaySplit revision to your candidate-owned Vercel Hobby project, with repository root as project root. Use FastAPI detection, the pinned Python version and `requirements.txt`. Keep secrets out of Git. Repository push or deployment requires the intended project/repository to be identified and accessible. The configuration keeps secret files and personal learning notes out of CLI uploads.
2. **Set server environment variables in the intended sandbox deployment.** Copy only `DATABASE_URL` and `DISPATCH_TOKEN` from ignored `.env.runtime`. Set `SUPABASE_URL`, `SUPABASE_AUDIENCE`, `CORS_ORIGINS` for browser clients, and `ADMIN_AUTH_SUBJECTS` for designated admins. Keep owner URLs in `.env.remote`. Keep the Supabase publishable key in the client configuration for Auth. Never use a service role key as a user token.
3. **Enable HePaid when fixtures are confirmed.** Use `PAYMENT_PROVIDER=hepaid`, `HEPAID_SECRET_KEY`, `HEPAID_FIXTURE_EMAIL_DOMAIN`, and confirmed `VERIFIED_CYCLE_LIMIT_KOBO` and `TRANSFER_FEE_RESERVE_KOBO`. Leave `HEPAID_ENABLE_TEST_IDENTITY_FIXTURE=0` until the organizer confirms a synthetic identity. If required, enable it and provide `HEPAID_TEST_IDENTITY_TYPE` and `HEPAID_TEST_IDENTITY_NUMBER` privately. Leave `HEPAID_PROVIDER_SAVINGS=0` for the PRD's internal goals. Ask the organizer for the approved recipient bank/account, authorized simulator, and fee/cap assumptions.
4. **Wire signed callbacks after HTTPS smoke checks.** Register the Vercel origin plus `/api/v1/webhooks/hepaid` in HePaid Test mode. Save the one-time endpoint secret privately as `HEPAID_WEBHOOK_SECRET` and apply the environment change before selecting Send test. Verify callback delivery, then provision a dedicated Wema test account, simulate a deposit, verify a linked beneficiary payout and check the internal savings journal. Enable `ADMIN_TEST_PAYIN_ENABLED=1` only if the authorized admin is using the sandbox test path.
5. **Enable the approved KYC and email options.** Select `KYC_PROVIDER=prembly` and configure the proven candidate-owned `PREMBLY_SECRET_KEY`, approved `PREMBLY_TEST_BVN` or `PREMBLY_TEST_NIN`, and `PREMBLY_TEST_AUTH_SUBJECTS`. Dojah remains an alternative after sandbox access and verification. Confirm the ZeptoMail From mailbox and allowed test recipients, then copy the existing `ZEPTOMAIL_*` settings and `NOTIFICATION_EMAIL_BACKEND=zeptomail` to Vercel. Exercise actual Auth and application emails separately.
6. **Activate the scheduler last.** In the authorized GitHub repository, add the same `DISPATCH_TOKEN` as an Actions secret. Set `PAY_SPLIT_URL` to the deployed origin. Keep `PAYSPLIT_SCHEDULER_ENABLED` disabled until the live sandbox, callback and operator tests are ready. Then verify one scheduled settlement and recover after an intentional missed tick.

7. **Prepare the submission.** Provide the final public GitHub URL and use [reviewer notes](REVIEWER_NOTES.md) to describe the observed deployment and remaining limits. Include an optional supplementary file only if it adds sanitized evidence within the 20 MB limit.
