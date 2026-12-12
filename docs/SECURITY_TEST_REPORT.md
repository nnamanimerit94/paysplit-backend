# Defensive security and financial integrity review

The December 12, 2026 review covered the candidate working tree based on commit `8458ed4`. The remediations were published and deployed in commit `a05622ac0d87c00ef859f3a36241f55416721157`. Hosted observations distinguish this release from evidence gathered on earlier revisions. See the [threat model](THREAT_MODEL.md), [test inventory](TEST_INVENTORY.md) and [requirements matrix](requirements-matrix.md).

## Executed checks

| Isolated run | Cases | Passed | Failed | Skipped | App line coverage | App branch coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Start of review | 123 | 123 | 0 | 0 | 78.32% | 63.61% |
| Final retest | 126 | 126 | 0 | 0 | 78.32% | 63.55% |

Both runs used Python 3.14, a fresh migrated PostgreSQL 18 database over a private Unix socket and coverage.py 7.18.0. Alembic found no model drift. The six PostgreSQL-only cases ran. The tests emitted one existing Starlette TestClient deprecation warning. Line and branch percentages use the app source denominator for each revision. The finance scenarios also include pure calculation tests, and the HTTP layer tests use local SQLite and controlled fixtures. No provider or production database receives traffic from the regression suite.

The regression command was `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m coverage run --branch --source=app -m pytest -q --junitxml=/tmp/paysplit-audit.xml`, with `TEST_DATABASE_URL` set to the disposable database URL. Use `python -m coverage json` to inspect missed branches. Redacted Gitleaks scans of the two-commit Git history and the Git-visible candidate file set found zero leaks. The binary's version command reported a build-process placeholder. pip-audit 2.10.1 checked all 35 pinned entries in requirements.txt against PyPI advisory data and reported zero known vulnerabilities or skipped entries. The check used `pip-audit -r requirements.txt --no-deps --disable-pip` against the complete pinned manifest. It does not cover image packages or undisclosed issues. No image, dynamic intrusion or hosted load scan was performed.

## Findings and disposition

| Severity | Finding and impact | Remediation and evidence |
| --- | --- | --- |
| High | HePaid salary credit treated pooled available funds as evidence for an individual deposit. A genuine event could have been recorded as spendable before funds for that salary were available. | The released worker stops before the FinanceService pay-in operation with `deposit_funding_unconfirmed`. A regression records one signed event and its verification job despite duplicate delivery, then asserts zero pay-ins and journals after verification. Transaction-specific spendability remains an external requirement. |
| High | The HePaid savings lookup was treated as terminal success with zero fees. An ambiguous provider result could settle an internal reservation prematurely. | The released worker holds wallet dispatch and verification with `wallet_credit_confirmation_unavailable`. Regression confirms the savings balance stays zero, funds stay reserved and no credit request is sent. The controlled bank payout still settles once. |
| Medium | SMTP acceptance and local delivery-state persistence have a failure window. A lost SMTP response or crash after acceptance can result in duplicate delivery after retry. | Open. Hosted dispatch remains paused. Stable Message-ID supports correlation. An operational reconciliation procedure or provider-backed send idempotency remains necessary before enabling unrestricted hosted delivery. |
| Medium | Application-wide abuse limits, immediate access-token invalidation, and exhausted database pool behavior have incomplete evidence. | Open. Existing controls include a 256 KiB streaming webhook limit, bounded pagination, JWKS refresh throttling and bounded job claims. Supabase owns recovery/session policy. App JWT tests cover malformed, unsupported and unknown-key inputs with a generic 401 and no token echo. |
| Medium | Runtime-path branches remain unverified, including provider ambiguity, environment/host mismatch, and production operational behavior. | Open. Local tests cover transaction rollback, simultaneous reservations, manual/auto cycle contention, duplicate jobs, stale leases, refund races and immutable journals. Hosted missed-tick recovery and sustained pool behavior remain separate acceptance checks. |

The bank payout uses pooled availability for preflight only. A shared provider-side reservation across candidates was not established. The signed-event regression seeds independent local funds for its bank payout check. Unresolved hold jobs stop after 16 attempts while the evidence and reservations remain durable. Redrive requires review after the supported provider evidence becomes available.

No critical finding was confirmed in this scoped review. The security assessment remains incomplete for exhaustive ownership/role cross-products, image scanning, provider recovery replay, production edge rate limits, provider outages and recovery under bounded load. Source review and regressions establish the described controls only.

## Genuine provider and hosted evidence

- Previous hosted observations verify HTTPS service endpoints, restricted runtime database connectivity and genuine Supabase JWT authentication. Existing hosted Prembly results include candidate sandbox BVN, face match and liveness checks.
- HePaid Test credential authenticated to read a funded merchant balance. One authorized Wema account creation returned HTTP 422, and exact candidate reference read-back returned 404. The durable guard remains. Candidate-attributable salary credit, wallet settlement and salary-funded disbursement remain blocked. [HePaid evidence](HEPAID_FEASIBILITY.md)
- Flutterwave Test created a static account and returned a succeeded, unsettled charge on read-back with unchanged available funds. The independent insufficient-balance transfer returned a provider-confirmed failure. Hosted unsigned and bad-signature requests returned 401. No genuine signed callback was recorded. Financial routing remains disabled. [Fallback evidence and comparison](PAYMENT_FALLBACK.md)
- The candidate observed Supabase password recovery mail at 03:25 WAT. The final Windows-only PKCE run verified callback and code exchange, password update and replacement sign-in at HTTP 200. Supabase rejected the verified old password with HTTP 400 `invalid_credentials` and hosted PaySplit accepted the replacement sign-in token at HTTP 200. One PaySplit notification was accepted by ZeptoMail through the application code and correlated in an isolated local database. The candidate confirmed receiving the app notification in the controlled inbox. Hosted jobs were left alone.
- The hosted scheduler is paused. The last hosted preflight returned 503 before authentication, and the probe-only worker and missed-tick recovery are exercised locally. [Deployment verification](deployment.md)

## Release status

GitHub CI passed and Vercel deployed the approved release. Hosted `/`, `/health`, `/ready`, `/docs` and `/openapi.json` returned 200. The published 41-path contract matched the hosted response. Unauthenticated `/api/v1/me` returned 401. Hosted scheduler activation and assessment submission remain pending. [GitHub CI](https://github.com/nnamanimerit94/paysplit-backend/actions/runs/48923839072) · [Vercel deployment](https://vercel.com/pay-split/paysplit-backend/AjAUpgT9YQ98dYFnfC3hs6d4FY47) Keep the ignored private guide, test credentials and confidential assessment materials outside the publication. Include actual sandbox limitations in the walkthrough.

### Historical pre-release read-only check

| Route or check | HTTP result | Client-observed duration |
| --- | ---: | ---: |
| `/health` | 200 | 2,719 ms |
| `/ready` | 200 | 1,603 ms |
| `/docs` | 200 | 312 ms |
| `/openapi.json` | 200 | 488 ms |
| `/api/v1/me` without credentials | 401 | 328 ms |
| `/api/v1/me` with saved test access token | 401 | Unrecorded |

The saved JWT reported an elapsed expiration. These are ordinary request durations without a verified instance startup signal. The first recovery listener closed without receiving a usable callback. No password changed and no post-recovery session was verified. The final public-candidate rescan found no Gitleaks matches and no exact private-value matches from the checked local secret classes.

The hosted OpenAPI JSON exactly matched the contract published at `8458ed4`. The succeeding published release adds only the root path, increasing the count from 40 to 41. All shared path definitions matched.

### Hosted dispatcher probe-only control

The post-release probe-only redeployment returned HTTP 401 for missing or invalid dispatch credentials and HTTP 200 for an authorized call using one inert job. PostgreSQL recorded completion once with no active lease, and a repeat authorized call claimed zero. Counts and row fingerprints matched for tracked financial, provider, notification and non-probe job records. The scoped website and API recheck returned HTTP 200 and the OpenAPI export matched. This is direct hosted verification. The separate GitHub scheduling result is tracked in the progress log. [Scheduler checks](progress.md#hosted-isolated-dispatcher-verified)

The probe-only setting restricts claims in the dispatcher. API ownership checks, webhook ingress and provider gates have their own controls. The runtime database snapshot uses a restricted role, and the existing grant test verifies the current table manifest and column permissions. Customer isolation is enforced in PaySplit handlers and queries. No broad tenant-level database policy or future-table grant is inferred. GitHub Actions and the CI secret scanner are pinned to source and image digests. The PostgreSQL CI service uses a mutable major-version image tag and the Python package manifest pins versions without hashes. Branch attestations and broader hosted abuse and pool checks remain outside the evidence gathered here.

The latest local follow-up passed 128 tests against isolated PostgreSQL with zero failures and skips and one existing TestClient warning. Alembic found no drift. These follow-up checks include the unpublished recovery-harness diagnostics and previous-password baseline comparison. The published release's baseline remains 126 passing cases.

## Final candidate review

The published API could execute a state that differed from the plan last shown to the caller. The local candidate binds the owner, resolved cycle, protected transaction state, rules, destinations, allocations and fee reserves to an expiring confirmation. The locked service recomputes and compares before any reservation. Stale and invalid confirmations return HTTP 409. Exact successful replays still return the original execution, including accepted requests from before the confirmation requirement. PostgreSQL tests cover changes to a rule, available funds, recipient details and fees, unused expiration, original replay after expiry, and competing manual and automatic execution. Cross-owner beneficiary edits, foreign execution and receipt reads and unauthorized administrator endpoint access are also exercised.

The candidate bounds the Psycopg engine per process at four pooled connections with zero overflow and three seconds for acquisition. An independent review identified overlapping auth-read and finance checkouts. The candidate releases the read transaction before opening a separate finance transaction. In isolated PostgreSQL, money reads succeed with only one slot available, complete saturation returns a sanitized HTTP 503, and requests recover when connections are released. This does not measure aggregate deployment capacity.

The final candidate passed **137 tests**, with zero failures or skips and one existing Starlette TestClient warning. Alembic found no drift. Application statement coverage was **79.54%** and branch coverage was **64.46%**. The exported OpenAPI is generated from the candidate; the hosted 41-path OpenAPI still matches published `a05622ac`. The dependency advisory scan checked 35 pinned packages and found zero known vulnerabilities at scan time. [Test inventory](TEST_INVENTORY.md)

### Reviewed limits

- **Distributed rate limiting.** Vercel documents an edge fixed-window rule for Hobby with limited rule count and IP or JA4 keys. That can cap shared ingress across instances, but it does not identify a verified PaySplit customer and can group unrelated users behind NAT. Auth operations also need the Supabase-side controls because clients call Supabase directly. An authenticated per-subject limit needs shared state, such as a bounded PostgreSQL counter or a managed rate store. No edge policy or shared identity quota was applied. The existing webhook streaming size cap, validation bounds and connection cap remain separate controls. [Vercel WAF rate limiting](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting)
- **JWT revocation.** PaySplit verifies the signature, trusted issuer, audience, expiry and session claims. It does not consult session state on every request. Sign-out and refresh revocation do not establish immediate invalidation of an already valid JWT. A targeted live session check on sensitive writes would require explicit reliability and privilege review. [Supabase sessions](https://supabase.com/docs/guides/auth/sessions)
- **Transaction pagination.** The existing UUID keyset gives a deterministic traversal of stable records. It is not chronological. The available PRD and scope require pagination and filtering without specifying an ordering contract. The candidate preserves the public UUID cursor contract.
- **SMTP ambiguity.** SMTP acceptance precedes persistence of the provider delivery ID. A lost response or worker crash can allow another submission. Stable identifiers help reconciliation but only a documented provider deduplication guarantee or an explicit ambiguity hold can establish behavior across retries. Hosted mail processing remains paused.

The next local follow-up adds a 64 KiB cap to API mutation bodies before JSON parsing, with separate handling retained for webhooks and the internal dispatcher. Controlled tests verify oversized requests with declared length and streamed chunks without that header. The full isolated PostgreSQL follow-up passed 139 tests with no failures, skips or migration drift. This request-size change has not been deployed and does not supply distributed rate limiting.

Final local acceptance of the request-body change also covered a valid stream at the exact limit and a bodyless KYC request using a controlled provider fixture. The final candidate passed 141 tests in isolated PostgreSQL without failures or skips. The candidate also closes the missing created-date and linked-rule fields on owner-scoped beneficiary detail. Provider-supplied beneficiary validation at save time, funded settlement, the natural GitHub scheduled wake-up, distributed rate limits, immediate JWT revocation and the SMTP ambiguity window remain disclosed.
