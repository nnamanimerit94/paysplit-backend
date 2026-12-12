# Defensive security and financial integrity review

The December 12, 2026 review covered the candidate working tree based on commit `8458ed4`. Existing hosted evidence refers to the deployed revision. The remediation in this report is local. See the [threat model](THREAT_MODEL.md), [test inventory](TEST_INVENTORY.md) and [requirements matrix](requirements-matrix.md).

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
| High | HePaid salary credit treated pooled available funds as evidence for an individual deposit. A genuine event could have been recorded as spendable before funds for that salary were available. | Local worker stops before the FinanceService pay-in operation with `deposit_funding_unconfirmed`. A regression records one signed event and its verification job despite duplicate delivery, then asserts zero pay-ins and journals after verification. Transaction-specific spendability remains an external requirement. |
| High | The HePaid savings lookup was treated as terminal success with zero fees. An ambiguous provider result could settle an internal reservation prematurely. | Local worker holds wallet dispatch and verification with `wallet_credit_confirmation_unavailable`. Regression confirms the savings balance stays zero, funds stay reserved and no credit request is sent. The controlled bank payout still settles once. |
| Medium | SMTP acceptance and local delivery-state persistence have a failure window. A lost SMTP response or crash after acceptance can result in duplicate delivery after retry. | Open. Hosted dispatch remains paused. Stable Message-ID supports correlation. An operational reconciliation procedure or provider-backed send idempotency remains necessary before enabling unrestricted hosted delivery. |
| Medium | Application-wide abuse limits, immediate access-token invalidation, and exhausted database pool behavior have incomplete evidence. | Open. Existing controls include a 256 KiB streaming webhook limit, bounded pagination, JWKS refresh throttling and bounded job claims. Supabase owns recovery/session policy. App JWT tests cover malformed, unsupported and unknown-key inputs with a generic 401 and no token echo. |
| Medium | Runtime-path branches remain unverified, including provider ambiguity, environment/host mismatch, and production operational behavior. | Open. Local tests cover transaction rollback, simultaneous reservations, manual/auto cycle contention, duplicate jobs, stale leases, refund races and immutable journals. Hosted missed-tick recovery and sustained pool behavior remain separate acceptance checks. |

The bank payout uses pooled availability for preflight only. A shared provider-side reservation across candidates was not established. The signed-event regression seeds independent local funds for its bank payout check. Unresolved hold jobs stop after 16 attempts while the evidence and reservations remain durable. Redrive requires review after the supported provider evidence becomes available.

No critical finding was confirmed in this scoped review. The security assessment remains incomplete for exhaustive ownership/role cross-products, image scanning, provider recovery replay, production edge rate limits, provider outages and recovery under bounded load. Source review and regressions establish the described controls only.

## Genuine provider and hosted evidence

- Previous hosted observations verify HTTPS service endpoints, restricted runtime database connectivity and genuine Supabase JWT authentication. Existing hosted Prembly results include candidate sandbox BVN, face match and liveness checks.
- HePaid Test credential authenticated to read a funded merchant balance. One authorized Wema account creation returned HTTP 422, and exact candidate reference read-back returned 404. The durable guard remains. Candidate-attributable salary credit, wallet settlement and salary-funded disbursement remain blocked. [HePaid evidence](HEPAID_FEASIBILITY.md)
- Flutterwave Test created a static account and returned a succeeded, unsettled charge on read-back with unchanged available funds. The independent insufficient-balance transfer returned a provider-confirmed failure. Hosted unsigned and bad-signature requests returned 401. No genuine signed callback was recorded. Financial routing remains disabled. [Fallback evidence and comparison](PAYMENT_FALLBACK.md)
- The candidate observed Supabase password recovery mail at 03:25 WAT. The fresh explicit-loopback PKCE request returned HTTP 200. Positive callback, password update and subsequent sign-in require separate confirmation. One PaySplit notification was accepted by ZeptoMail through the application code and correlated in an isolated local database. The candidate confirmed receiving the app notification in the controlled inbox. Hosted jobs were left alone.
- The hosted scheduler is paused. The last hosted preflight returned 503 before authentication, and the probe-only worker and missed-tick recovery are exercised locally. [Deployment verification](deployment.md)

## Release status

The audit changes are local and have a passing PostgreSQL suite. Publication, a new Vercel deployment, hosted scheduler activation and submission each require their existing operator decision. Keep the ignored private guide, test credentials and confidential assessment materials outside the publication. Include actual sandbox limitations in the walkthrough.

### Hosted read-only check during the audit

| Route or check | HTTP result | Client-observed duration |
| --- | ---: | ---: |
| `/health` | 200 | 2,719 ms |
| `/ready` | 200 | 1,603 ms |
| `/docs` | 200 | 312 ms |
| `/openapi.json` | 200 | 488 ms |
| `/api/v1/me` without credentials | 401 | 328 ms |
| `/api/v1/me` with saved test access token | 401 | Unrecorded |

The saved JWT reported an elapsed expiration. These are ordinary request durations without a verified instance startup signal. The first recovery listener closed without receiving a usable callback. No password changed and no post-recovery session was verified. The final public-candidate rescan found no Gitleaks matches and no exact private-value matches from the checked local secret classes.

The hosted OpenAPI JSON exactly matched the contract published at `8458ed4`. The local candidate adds only the root path, increasing the count from 40 to 41. All shared path definitions matched.
